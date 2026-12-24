"""Offline checks for the worktree, Git index and outgoing commits. Python 3.9+."""
import ast
import collections
import hashlib
import stat
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from windows_paths import disk_path

ROOT = Path(__file__).resolve().parents[2]
LIMIT = 10 * 1024 * 1024
BLOCK = re.compile(
    r"(^|/)(codex_design_local|__pycache__|node_modules|\.pytest_cache|\.cache|"
    r"日志|字体|模型|备份|归档|缓存|临时文件|技能|素材|实验|\.venv)(/|$)|"
    r"^(work|backups|archives|models|fonts|cache|temp|tools/stable|assets/icons/png|"
    r"AI_Skills/(codex-adaptation-30|codex-skills-14|video-depth-pose/assets/models)|experiments/[^/]+/outputs)/|"
    r"(^|/)(\.env(\..*)?|auth\.json|\.sandbox-secrets|\.codex-global-state\.json|desktop\.ini|thumbs\.db|\.DS_Store)$|"
    r"\.(ttf|otf|ttc|pt|pth|onnx|safetensors|ckpt|gguf|py[co]|tmp|bak|lnk|log|bundle|zip|7z|rar)$|"
    r"^plugins/codex-design-(visuals|workflows)/(skills|references)/|"
    r"^logs/(?!README\.md$)", re.I
)


SECRET = re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|AKIA[0-9A-Z]{16}")


def git(*args, data=None):
    return subprocess.run(["git", "-c", "core.longpaths=true", *args], input=data, cwd=ROOT, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, check=True).stdout


def check_path(path, size, mode):
    if path != ".codex/.env.example" and BLOCK.search(path):
        raise ValueError("禁止发布本地资源、缓存或备份：" + path)
    if mode not in ("100644", "100755") or size > LIMIT:
        raise ValueError("禁止发布链接、子模块或超过 10 MiB 的文件：" + path)


def local_root():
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
        return local
    return ROOT.parent / "Codex_Design_Local"


def check_content(blobs, base):
    # Check only new objects. Existing tracked originals may also have local backups.
    if base:
        known = {row.split(b"\t", 1)[0].split()[2] for row in git("ls-tree", "-rz", base).split(b"\0") if row}
        blobs = {oid: path for oid, path in blobs.items() if oid not in known}
    if not blobs:
        return
    wanted = collections.defaultdict(dict)
    batch = []
    for oid, path in blobs.items():
        batch.append((oid, path))
        if len(batch) == 16:
            collect_fingerprints(batch, wanted)
            batch.clear()
    if batch:
        collect_fingerprints(batch, wanted)
    compare_local(wanted)


def collect_fingerprints(batch, wanted):
    stream = git("cat-file", "--batch", data=b"".join(oid + b"\n" for oid, _ in batch))
    pos = 0
    for oid, path in batch:
        end = stream.index(b"\n", pos)
        size = int(stream[pos:end].split()[-1])
        data = stream[end + 1:end + 1 + size]
        pos = end + 2 + size
        if not data:
            continue
        if SECRET.search(data):
            raise ValueError("疑似私钥或长期访问密钥，禁止发布：" + path)
        pointer = re.fullmatch(rb"version https://git-lfs.github.com/spec/v1\noid sha256:([0-9a-f]{64})\nsize (\d+)\n?", data)
        if pointer:
            wanted[int(pointer[2])][pointer[1].decode()] = path
        wanted[size][hashlib.sha256(data).hexdigest()] = path


def compare_local(wanted):
    def fail(error):
        raise error

    for root in {local_root(), Path("D:/Codex_Design_Local")}:
        if not root.is_dir():
            continue
        for directory, dirs, files in os.walk(root, onerror=fail):
            parent = Path(directory)
            dirs[:] = [d for d in dirs if not is_link(parent / d)]
            for name in files:
                file = parent / name
                if is_link(file):
                    continue
                size = file.stat().st_size
                if size not in wanted:
                    continue
                digest = hashlib.sha256()
                with file.open("rb") as inp:
                    for block in iter(lambda: inp.read(1024 * 1024), b""):
                        digest.update(block)
                match = wanted[size].get(digest.hexdigest())
                if match:
                    raise ValueError("内容与本机专用资源相同，禁止发布：" + match)


def is_link(path):
    return path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT


def tree(revision, blobs):
    for item in git("ls-tree", "-rlz", revision).split(b"\0"):
        if not item:
            continue
        meta, name = item.split(b"\t", 1)
        mode, kind, oid, size = meta.split()
        check_path(name.decode(), int(size) if size.isdigit() else 0, mode.decode())
        blobs[oid] = name.decode()


def index():
    # Read the staged blobs, including git add -f and partial staging.
    items = [r.split(b"\t", 1) for r in git("ls-files", "-sz").split(b"\0") if r]
    ids = b"".join(meta.split()[1] + b"\n" for meta, _ in items)
    sizes = git("cat-file", "--batch-check=%(objectsize)", data=ids).splitlines()
    if not items or len(sizes) != len(items):
        raise ValueError("无法核对暂存内容")
    blobs = {}
    for (meta, name), size in zip(items, sizes):
        mode, oid, stage = meta.split()
        if stage != b"0":
            raise ValueError("存在未解决的冲突")
        check_path(name.decode(), int(size), mode.decode())
        blobs[oid] = name.decode()
    try:
        base = git("rev-parse", "--verify", "HEAD").decode().strip()
    except subprocess.CalledProcessError:
        base = None
    check_content(blobs, base)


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
    blobs = {}
    tree(new, blobs)
    for commit in git("rev-list", *refs).decode().splitlines():
        if commit != new:
            tree(commit, blobs)
    check_content(blobs, old if len(refs) == 2 else None)


def install_hooks(check_only=False):
    # Preserve the standard LFS pre-push hook and never replace a custom hook.
    hooks = Path(git("rev-parse", "--git-path", "hooks").decode().strip())
    if not hooks.is_absolute():
        hooks = ROOT / hooks
    if hooks.resolve() != ROOT / ".git/hooks" or (hooks.exists() and is_link(hooks)):
        raise ValueError("存在自定义 hooksPath，未覆盖")
    if not check_only:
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
        if os.path.lexists(path) and (is_link(path) or not path.is_file()):
            raise ValueError("Git hook 路径异常，已保留原件：" + name)
        if path.exists():
            old = path.read_text("utf-8")
            if old == text:
                continue
            lines = old.strip().splitlines()
            if not (name == "pre-push" and len(lines) == 3 and lines[0] == "#!/bin/sh"
                    and lines[1].startswith("command -v git-lfs ") and lines[2] == 'git lfs pre-push "$@"'):
                raise ValueError("已有自定义 Git hook，未覆盖：" + name)
        pending[path] = text
    if check_only:
        return bool(pending)
    for path, text in pending.items():
        if path.exists():
            backup = path.with_suffix(".lfs-original")
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
        path.write_bytes(text.encode())
        path.chmod(0o755)


def changes():
    paths = set()
    for args in [("diff",), ("diff", "--cached")]:
        paths.update(git(*args, "--no-renames", "--name-only", "-z").decode().split("\0"))
    paths.update(git("ls-files", "--others", "--exclude-standard", "-z").decode().split("\0"))
    return sorted(paths - {""})


def audit(mode="audit"):
    root = disk_path(ROOT)
    if mode == "audit":
        index()
        paths = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").decode().split("\0")
    else:
        paths = changes()
        # Deleted/renamed targets may break links in otherwise unchanged documents.
        if mode == "changed" and any(not (root / p).is_file() for p in paths):
            paths = set(paths) | set(git("ls-files", "-z", "--", "*.md").decode().split("\0"))
    duplicates = collections.defaultdict(list)
    errors = []
    for rel in filter(None, paths):
        f = root / rel
        if f.is_symlink():
            errors.append(rel + " 禁止链接")
            continue
        if not f.is_file():
            continue
        try:
            if not f.resolve().is_relative_to(root) or f.is_symlink():
                raise ValueError("文件指向仓库外或使用链接")
            check_path(rel, f.stat().st_size, "100644")
            if SECRET.search(f.read_bytes()):
                raise ValueError("疑似私钥或长期访问密钥")
            if f.suffix == ".py":
                ast.parse(f.read_text("utf-8-sig"), filename=rel)
            if f.suffix == ".md" and mode != "fast":
                for link in re.findall(r"\[[^\]\n]*\]\(([^)\n]+)\)", f.read_text("utf-8-sig")):
                    target = unquote(link.strip("<>").split("#")[0])
                    if not target or re.match(r"^\w+:", target):
                        continue
                    if target.startswith(("/", "\\")):
                        raise ValueError("文档应使用相对路径")
                    dest = (f.parent / target).resolve()
                    for folder in ("Graphic_Design/skills", "Graphic_Design/references", "promote-creative-workflow"):
                        if f.is_relative_to(root / "AI_Skills" / folder):
                            roots = [folder] if folder == "promote-creative-workflow" else ["Graphic_Design/skills", "Graphic_Design/references"]
                            if not any(dest.is_relative_to(root / "AI_Skills" / r) for r in roots):
                                errors.append(rel + " 引用超出插件目录：" + target)
                    if not dest.is_relative_to(root) or not dest.exists():
                        errors.append(rel + " 引用失效：" + target)
            if mode == "audit" and f.stat().st_size > 4096 and not rel.startswith("plugins/"):
                duplicates[f.read_bytes()].append(rel)
        except (SyntaxError, UnicodeError, ValueError) as exc:
            errors.append(rel + " " + (exc.msg if isinstance(exc, SyntaxError) else str(exc)))
    if mode == "fast":
        if errors:
            raise ValueError("\n".join(errors))
        return
    for group in duplicates.values():
        if len(group) > 1:
            print("重复文件（保留）：" + " / ".join(group))
    for file, pattern in [
        ("tools/task_menu_v1.ps1", r"'([^'\n]+\.ps1)'"),
        ("tools/bootstrap_workspace.ps1", r'(?m)^\s+"((?:tools|\.codex)\\[^"\n]+\.(?:ps1|json))",?$')
    ]:
        for rel in re.findall(pattern, (root / file).read_text("utf-8-sig")):
            base = root / "tools" if file.endswith("menu_v1.ps1") else root
            if not (base / rel).is_file():
                errors.append(file + " 缺少入口：" + rel)
    if errors:
        raise ValueError("\n".join(errors))
    if mode != "audit":
        return
    local = local_root()
    if local.is_dir():
        for rel in ("字体", "技能", "备份", "归档", "素材", "实验", "缓存", "临时文件",
                    "模型/video-depth-pose/yolo11n-pose.pt",
                    "模型/video-depth-pose/depth-anything-v2-small/model.safetensors"):
            if not (local / rel).exists():
                print("本机可选资源缺失：" + rel)
    else:
        print("本机未找到外置资源目录。")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["audit", "--snapshot"]:
        ROOT = Path(os.environ["GIT_WORK_TREE"]).resolve()
    try:
        mode = sys.argv[1]
        if mode == "check-hooks":
            # Distinguish missing managed hooks from local customizations.
            sys.exit(2 if install_hooks(check_only=True) else 0)
        elif mode in ("changed", "fast"):
            audit(mode)
        elif mode == "paths":
            import json
            print(json.dumps(changes()))
        elif mode == "push":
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
