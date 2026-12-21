"""Offline checks for the worktree, Git index and outgoing commits. Python 3.9+."""
import ast
import collections
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
LIMIT = 10 * 1024 * 1024
BLOCK = re.compile(
    r"(^|/)(codex_design_local|__pycache__|node_modules|\.pytest_cache|\.cache|"
    r"字体|模型|备份|归档|缓存|临时文件|技能|素材|实验|\.venv)(/|$)|"
    r"^(work|backups|archives|models|fonts|cache|temp|tools/stable|assets/icons/png|"
    r"AI_Skills/(codex-adaptation-30|codex-skills-14|video-depth-pose/assets/models)|experiments/[^/]+/outputs)/|"
    r"(^|/)(\.env(\..*)?|auth\.json|desktop\.ini|thumbs\.db|\.DS_Store)$|"
    r"\.(ttf|otf|ttc|pt|pth|onnx|safetensors|ckpt|gguf|py[co]|tmp|bak|lnk|log|bundle|zip|7z|rar)$|"
    r"^logs/(?!README\.md$)", re.I
)


def git(*args, data=None):
    return subprocess.run(["git", *args], input=data, cwd=ROOT, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, check=True).stdout


def check_path(path, size, mode):
    if path != ".codex/.env.example" and BLOCK.search(path):
        raise ValueError("禁止发布本地资源、缓存或备份：" + path)
    if mode not in ("100644", "100755") or size > LIMIT:
        raise ValueError("禁止发布链接、子模块或超过 10 MiB 的文件：" + path)


def tree(revision):
    for item in git("ls-tree", "-rlz", revision).split(b"\0"):
        if not item:
            continue
        meta, name = item.split(b"\t", 1)
        mode, kind, oid, size = meta.split()
        check_path(name.decode(), int(size) if size.isdigit() else 0, mode.decode())


def index():
    # Read the staged blobs, including git add -f and partial staging.
    items = [r.split(b"\t", 1) for r in git("ls-files", "-sz").split(b"\0") if r]
    ids = b"".join(meta.split()[1] + b"\n" for meta, _ in items)
    sizes = git("cat-file", "--batch-check=%(objectsize)", data=ids).splitlines()
    if not items or len(sizes) != len(items):
        raise ValueError("无法核对暂存内容")
    for (meta, name), size in zip(items, sizes):
        mode, _, stage = meta.split()
        if stage != b"0":
            raise ValueError("存在未解决的冲突")
        check_path(name.decode(), int(size), mode.decode())


def outgoing(old, new):
    if not all(re.fullmatch(r"[a-f0-9]{40,64}", ref) for ref in (old, new)):
        raise ValueError("无效 Git 引用")
    if not new.strip("0"):
        return
    git("rev-parse", "--verify", new + "^{commit}")
    refs = [new]
    if old.strip("0"):
        try:
            git("cat-file", "-e", old + "^{commit}")
        except subprocess.CalledProcessError:
            pass
        else:
            refs.append("^" + old)
    tree(new)
    for commit in git("rev-list", *refs).decode().splitlines():
        if commit != new:
            tree(commit)


def install_hooks():
    # Preserve the standard LFS pre-push hook and never replace a custom hook.
    hooks = Path(git("rev-parse", "--git-path", "hooks").decode().strip())
    if not hooks.is_absolute():
        hooks = ROOT / hooks
    if hooks.resolve() != (ROOT / ".git/hooks").resolve():
        raise ValueError("存在自定义 hooksPath，未覆盖")
    hooks.mkdir(exist_ok=True)
    cmd = 'python.exe -I -B tools/lib/repository_guard.py '
    wrappers = {"pre-commit": cmd + "index || exit 1\n",
                "pre-push": 'updates=$(cat)\nprintf "%s\\n" "$updates" | ' + cmd +
                            'push || exit 1\nif [ -n "$updates" ]; then\n'
                            '  printf "%s\\n" "$updates" | git lfs pre-push "$@" || exit 1\nfi\n'}
    pending = {}
    for name, body in wrappers.items():
        path = hooks / name
        text = "#!/bin/sh\n# Codex Design repository guard v1\n" + body
        if path.exists():
            old = path.read_text("utf-8")
            if old == text:
                continue
            lines = old.strip().splitlines()
            if not (name == "pre-push" and len(lines) == 3 and lines[0] == "#!/bin/sh"
                    and lines[1].startswith("command -v git-lfs ") and lines[2] == 'git lfs pre-push "$@"'):
                raise ValueError("已有自定义 Git hook，未覆盖：" + name)
        pending[path] = text
    for path, text in pending.items():
        if path.exists():
            backup = path.with_suffix(".lfs-original")
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
        path.write_bytes(text.encode())
        path.chmod(0o755)


def audit():
    index()
    paths = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").decode().split("\0")
    duplicates = collections.defaultdict(list)
    errors = []
    for rel in filter(None, paths):
        f = ROOT / rel
        if not f.is_file():
            continue
        try:
            if not f.resolve().is_relative_to(ROOT) or f.is_symlink():
                raise ValueError("文件指向仓库外或使用链接")
            check_path(rel, f.stat().st_size, "100644")
            if f.suffix == ".py":
                ast.parse(f.read_text("utf-8-sig"), filename=rel)
            if f.suffix == ".md":
                for link in re.findall(r"\[[^\]\n]*\]\(([^)\n]+)\)", f.read_text("utf-8-sig")):
                    target = unquote(link.strip("<>").split("#")[0])
                    if not target or re.match(r"^\w+:", target):
                        continue
                    if target.startswith(("/", "\\")):
                        raise ValueError("文档应使用相对路径")
                    dest = (f.parent / target).resolve()
                    if not dest.is_relative_to(ROOT) or not dest.exists():
                        errors.append(rel + " 引用失效：" + target)
            if f.stat().st_size > 4096 and not rel.startswith("plugins/"):
                duplicates[f.read_bytes()].append(rel)
        except (SyntaxError, UnicodeError, ValueError) as exc:
            errors.append(rel + " " + (exc.msg if isinstance(exc, SyntaxError) else str(exc)))
    for group in duplicates.values():
        if len(group) > 1:
            print("重复文件（保留）：" + " / ".join(group))
    for file, pattern in [
        ("tools/task_menu_v1.ps1", r"'([^'\n]+\.ps1)'"),
        ("tools/bootstrap_workspace.ps1", r'(?m)^\s+"((?:tools|\.codex)\\[^"\n]+\.(?:ps1|json))",?$')
    ]:
        for rel in re.findall(pattern, (ROOT / file).read_text("utf-8-sig")):
            base = ROOT / "tools" if file.endswith("menu_v1.ps1") else ROOT
            if not (base / rel).is_file():
                errors.append(file + " 缺少入口：" + rel)
    if errors:
        raise ValueError("\n".join(errors))
    env = os.getenv("CODEX_DESIGN_LOCAL")
    if not env and os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
                env = winreg.QueryValueEx(key, "CODEX_DESIGN_LOCAL")[0]
        except OSError:
            pass
    if env:
        local = Path(env).resolve()
        if not Path(env).is_absolute() or local.is_relative_to(ROOT) or ROOT.is_relative_to(local):
            raise ValueError("本地资源目录必须独立于仓库")
        for rel in ("字体", "技能", "备份", "归档", "素材", "实验", "缓存", "临时文件",
                    "模型/video-depth-pose/yolo11n-pose.pt",
                    "模型/video-depth-pose/depth-anything-v2-small/model.safetensors"):
            if not (local / rel).exists():
                print("本机可选资源缺失：" + rel)
    else:
        print("本机未设置 CODEX_DESIGN_LOCAL，未验证外置资源。")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        mode = sys.argv[1]
        if mode == "push":
            for line in sys.stdin:
                if line.strip():
                    _, new, _, old = line.split()
                    outgoing(old, new)
        elif mode == "branch":
            outgoing(git("rev-parse", "origin/main").decode().strip(), git("rev-parse", "HEAD").decode().strip())
        else:
            {"index": index, "audit": audit, "install": install_hooks}[mode]()
    except Exception as err:
        print(str(err) if isinstance(err, ValueError) else "仓库保护检查失败：" + type(err).__name__)
        sys.exit(1)
