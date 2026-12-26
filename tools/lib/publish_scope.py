"""Interactive offline preparation. Never contacts a remote or resets the index."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import repository_guard as guard


def git(*args, env=None, data=None):
    return subprocess.run(["git", "-c", "core.longpaths=true", *args], cwd=guard.ROOT, env=env, input=data,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout


def paths(*args, env=None):
    return set(git(*args, "-z", env=env).decode().split("\0")) - {""}


def confirm(prompt):
    if input(prompt + " 是否继续？（Y/N）").strip() not in ("Y", "y"):
        raise ValueError("已取消。")


def state():
    return (git("branch", "--show-current").decode().strip(),
            git("rev-parse", "HEAD").decode().strip(), git("write-tree"))


def select(mode, names, staged):
    if mode == "1":
        chosen = staged
    elif mode == "2":
        nums = input("输入文件编号，用空格分隔：").split()
        if not nums or any(not n.isdecimal() or not 1 <= int(n) <= len(names) for n in nums):
            raise ValueError("编号无效。")
        chosen = {names[int(n)-1] for n in nums}
        if staged - chosen:
            raise ValueError("存在未选中的已暂存文件，已保留暂存区。")
    elif mode == "3":
        chosen = set(names)
    else:
        raise ValueError("已取消。")
    if not chosen:
        raise ValueError("所选范围为空。")
    return chosen


def add(mode, chosen, env=None):
    if mode == "1":
        return
    # Preview and stage the same literal paths. Unrelated CRLF files must never be re-added.
    # A staged deletion has no working path to pass to git add.
    existing = paths("ls-files", "--cached", "--others", "--exclude-standard", env=env)
    batch = sorted(chosen & existing)
    if batch:
        try:
            git("--literal-pathspecs", "add", "--all", "--pathspec-from-file=-",
                "--pathspec-file-nul", env=env, data=("\0".join(batch)+"\0").encode())
        except subprocess.CalledProcessError as exc:
            if b"would be replaced by" in (exc.stderr or b""):
                raise ValueError("所选文件存在 LF/CRLF 换行冲突，请按 .gitattributes 统一换行后重试。") from None
            raise


def preview(mode, chosen, index):
    with tempfile.TemporaryDirectory(dir=index.parent) as tmp:
        alt = Path(tmp) / "index"
        env = dict(os.environ, GIT_INDEX_FILE=str(alt))
        # Build from the staged tree without copying stale filesystem stat data.
        git("read-tree", git("write-tree").decode().strip(), env=env)
        add(mode, chosen, env)
        diff = ("diff", "--cached", "--no-renames")
        actual = paths(*diff, "--name-only", env=env)
        if not actual or actual - chosen:
            raise ValueError("暂存预览为空或包含范围外文件，请重新检查。")
        git(*diff, "--check", env=env)
        summary = git("-c", "core.quotepath=false", *diff, "--name-status", env=env).decode()
        return git("write-tree", env=env), summary, paths(*diff, "--name-only", "--diff-filter=D", env=env)


def validate(tree, index):
    # Validate only the proposed tree. Run trusted validators from this checkout,
    # never executable code from an arbitrary staged snapshot.
    oid = tree.decode().strip()
    guard.tree(oid, {})
    with tempfile.TemporaryDirectory(dir=guard.disk_path(index.parent)) as tmp:
        # Keep extended syntax for cleanup only, never pass it to Git.
        root = index.parent / Path(tmp).name / "snapshot"
        root.mkdir()
        env = dict(os.environ, GIT_DIR=str(index.parent), GIT_INDEX_FILE=str(root.parent / "index"),
                   GIT_WORK_TREE=str(root), GIT_LFS_SKIP_SMUDGE="1", GIT_ALLOW_PROTOCOL="")
        git("read-tree", oid, env=env)
        git("checkout-index", "--all", "--prefix=" + root.as_posix() + "/", env=env)
        subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(guard.ROOT / "tools/validate_repository.ps1"), "-Snapshot", "-NoPause"],
                       cwd=root, env=env, check=True)


def prepare(branch, base):
    index = Path(git("rev-parse", "--absolute-git-dir").decode().strip()) / "index"
    if any((index.parent / x).exists() for x in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD",
                                                "rebase-apply", "rebase-merge", "sequencer")):
        raise ValueError("存在未完成的 Git 操作。")
    if git("ls-files", "-u"):
        raise ValueError("请先解决冲突。")
    initial = state()
    head = initial[1]
    if initial[0] != branch or git("rev-list", "--count", head+".."+base).strip() != b"0":
        raise ValueError("分支改变或远程领先，请先同步。")
    if head != base:
        print("本次还将推送以下已有提交：")
        print(git("log", "--oneline", base+".."+head).decode())
    names = guard.changes()
    if names:
        staged = paths("diff", "--cached", "--no-renames", "--name-only")
        for i, name in enumerate(names, 1):
            print(i, "[已暂存]" if name in staged else "        ", name)
        mode = input("1 仅已暂存内容   2 按编号取完整文件   3 全部改动   回车取消：").strip()
        chosen = select(mode, names, staged)
        tree, summary, deleted = preview(mode, chosen, index)
        print("待提交清单（D 为删除）：\n" + summary)
        if deleted:
            confirm("本次包含删除。")
        message = input("提交说明（留空取消）：").strip()
        if not message:
            raise ValueError("已取消。")
        if "\ufffd" in message or "\x00" in message:
            raise ValueError("提交说明包含无效字符，请检查输入编码。")
        print("提交说明：" + message)
        confirm("提交上述内容并推送到 origin/" + branch + "。")
    elif head == base:
        print("无需发布。")
        return None
    else:
        confirm("仅推送上述已有提交到 origin/" + branch + "。")

    validate(tree if names else git("rev-parse", "HEAD^{tree}"), index)
    if state() != initial:
        raise ValueError("分支、提交或暂存区已变化。")
    if names:
        if mode == "3" and set(guard.changes()) != chosen:
            raise ValueError("全部改动的路径清单发生变化。")
        if preview(mode, chosen, index)[0] != tree:
            raise ValueError("确认后内容发生变化，请重新选择。")
        # Never expand the real index to files created after preview.
        add(mode, chosen)
        expected = (branch, head, tree)
        if state() != expected:
            raise ValueError("实际暂存与预览不一致，请复查暂存区。")
        guard.index()
        git("diff", "--cached", "--check")
        if state() != expected:
            raise ValueError("提交前检测到并发修改。")
        payload = (message + "\n").encode("utf-8")
        git("-c", "i18n.commitEncoding=UTF-8", "commit", "-F", "-", data=payload)
        current = state()
        if (current[0] != branch or git("rev-parse", "HEAD^{tree}") != tree or
                git("rev-parse", "HEAD^").decode().strip() != head):
            raise ValueError("提交与预览不符，已停止推送。")
        if git("cat-file", "commit", current[1]).partition(b"\n\n")[2] != payload:
            raise ValueError("本地提交说明与预览不符，已停止推送。请检查提交和 Git 钩子。")
        head = current[1]
        print("已创建本地提交。")
    guard.outgoing(base, head)
    return head


if __name__ == "__main__":
    # -I ignores PYTHONUTF8. Windows pipes otherwise use the ANSI code page.
    if not sys.stdin.isatty():
        sys.stdin.reconfigure(encoding="utf-8-sig", errors="strict")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        result = prepare(sys.argv[1], sys.argv[2])
        if result:
            with Path(sys.argv[3]).open("x", encoding="ascii") as out:
                out.write(result)
    except UnicodeDecodeError:
        sys.exit("输入不是有效的 UTF-8，请核对终端或管道编码。")
    except ValueError as exc:
        sys.exit(str(exc))
    except (EOFError, KeyboardInterrupt):
        sys.exit("已取消。")
    except (OSError, subprocess.CalledProcessError):
        sys.exit("发布准备失败，请检查 Git 状态、格式和验证结果。已保留本地修改。")
