"""Install the global Codex skill set without distributing local skill data."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from windows_paths import cli_tempdir, disk_path
from network_retry import retry_read

ROOT = Path(__file__).resolve().parents[2]
HOME = disk_path(Path.home())
DEST = HOME / ".codex/skills"
LEGACY = HOME / ".agents/skills"
BACKUP = HOME / ".codex/backups/skill-sync" / uuid.uuid4().hex
CONFIG = json.loads((ROOT / "tools/config/codex_capabilities.json").read_text("utf8"))
AUTO = set(CONFIG["automaticSkills"])
ITEMS = CONFIG["skills"]
ID = r"[a-z0-9][a-z0-9-]*"


def safe(path):
    if path.resolve() != path.absolute() or not path.resolve().is_relative_to(HOME.resolve()):
        raise ValueError(f"拒绝修改链接或越界路径 {path}")
    return path


def entries(item):
    return {"": item.get("id", item["name"]), **item.get("nested", {})}


def validate():
    ids, dirs = set(), set()
    for item in ITEMS:
        folder = item["name"]
        if (not re.fullmatch(f"(?:superpowers/)?{ID}", folder) or folder in dirs
                or item["scope"] != "codex" or item["type"] not in ("snapshot", "entry", "github")):
            raise ValueError(folder)
        dirs.add(folder)
        if item["type"] == "github":
            repo = item["repository"]
            if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or not re.fullmatch("[a-f0-9]{40}", CONFIG["revisions"][repo]):
                raise ValueError(repo)
            src = item["sourcePath"]
            if src != "." and any(not re.fullmatch(r"[.\w-]+", p) or p in (".", "..") for p in src.split("/")):
                raise ValueError(src)
        for sub, name in entries(item).items():
            if (sub and not all(re.fullmatch(ID, x) for x in sub.split("/"))) or name in ids or not re.fullmatch(ID, name):
                raise ValueError(name)
            ids.add(name)
    if len(ids) != 71 or CONFIG["automaticSkills"] != []:
        raise ValueError("全局技能清单与调用策略不完整")
    return ids


def check_id(path, name):
    header = (path / "SKILL.md").read_text("utf-8-sig").split("---", 2)
    if len(header) != 3 or header[0].strip() or not re.search(
            r"""(?m)^name:[ \t]*["']?""" + re.escape(name) + r"""["']?[ \t]*$""", header[1]):
        raise ValueError(f"技能 ID 与预期的 {name} 不符：{path}")


def policy(data, implicit):
    text = data.decode("utf-8-sig")
    nl = "\r\n" if "\r\n" in text else "\n"
    blocks = list(re.finditer(r"(?m)^policy[ \t]*:.*$", text))
    flag = "allow_implicit_invocation"
    value = str(implicit).lower()
    if not blocks:
        if implicit:
            return data
        text = text.rstrip("\r\n") + nl + "policy:" + nl + "  " + flag + ": false" + nl
    else:
        if len(blocks) != 1 or not re.fullmatch(r"policy\s*:\s*(?:#.*)?", blocks[0][0]):
            raise ValueError("策略格式复杂，保留原文件")
        start = blocks[0].end() + 1
        tail = text[start:]
        block = re.split(r"(?m)^(?=[^\s#])", tail, maxsplit=1)[0]
        found = list(re.finditer(r"(?m)^[ \t]+allow_implicit_invocation\s*:[ \t]*(true|false)[ \t]*(?:#.*)?\r?$", block))
        if len(found) == 1:
            a, b = found[0].span(1)
            text = text[:start+a] + value + text[start+b:]
        elif flag in block:
            raise ValueError("调用策略无法安全合并")
        elif not implicit:
            text = text[:start].rstrip("\r\n") + nl + "  " + flag + ": false" + nl + tail
    return text.encode("utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf8")


def configure(folder, item, mode):
    for sub, name in entries(item).items():
        here = folder / sub
        check_id(here, name)
        ui = here / "agents/openai.yaml"
        if mode != "stage":
            safe(ui)
        old = ui.read_bytes() if ui.exists() else b""
        new = policy(old, name in AUTO)
        if new == old:
            continue
        if mode == "check":
            raise ValueError(f"调用策略不同：{name}")
        if mode == "apply" and ui.exists():
            backup = safe(BACKUP / "policy" / ui.relative_to(DEST))
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ui, backup)
            if backup.read_bytes() != old:
                raise ValueError("备份校验失败")
        ui.parent.mkdir(parents=True, exist_ok=True)
        tmp = ui.with_name(uuid.uuid4().hex + ".tmp")
        tmp.write_bytes(new)
        if (ui.read_bytes() if ui.exists() else b"") != old:
            raise ValueError(f"文件已被修改：{ui}")
        tmp.replace(ui)


def files(folder):
    result = {}
    for f in folder.rglob("*"):
        if f.is_symlink() or f.resolve() != f.absolute():
            raise ValueError(f"目录含链接：{f}")
        if f.is_file():
            result[f.relative_to(folder)] = hashlib.sha256(f.read_bytes()).digest()
    return result


def migrate(mode):
    for name in ("dws", "agent-reach", "gpt-image-2-style-library", "microsoft-foundry", "superpowers"):
        src, dst = LEGACY / name, safe(DEST / name)
        if not os.path.lexists(src):
            continue
        if mode == "check":
            raise ValueError(f"存在旧入口：{src}")
        if name == "superpowers" and src.resolve() == HOME / ".codex/superpowers/skills":
            safe(src.parent)
        else:
            safe(src)
        original = files(src.resolve())
        if not original:
            raise ValueError(f"旧入口为空，保留原件：{name}")
        # Only compare an existing destination. A missing one needs a first copy.
        present = os.path.lexists(dst)
        if present:
            existing = files(dst)
            if any(existing.get(k) != v for k, v in original.items()):
                raise ValueError(f"两处内容不一致，保留原件：{name}")
        for item in ITEMS:
            if item["name"].split("/")[0] == name:
                for sub, key in entries(item).items():
                    check_id(LEGACY / item["name"] / sub, key)
        if not present:
            # Publish a verified copy only. Interrupted copies must not block retries.
            dst.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=dst.parent) as tmp:
                staged = Path(tmp) / name
                shutil.copytree(src.resolve(), staged, symlinks=True)
                if files(staged) != original or files(src.resolve()) != original:
                    raise ValueError("旧入口复制校验失败")
                if os.path.lexists(dst):
                    raise ValueError(f"迁移期间出现新目录，保留原件：{name}")
                staged.rename(dst)
        after = files(dst)
        if any(k not in after or after[k] != v for k, v in original.items()) or files(src.resolve()) != original:
            raise ValueError("旧入口迁移校验失败")
        saved = safe(BACKUP / "legacy" / name)
        saved.parent.mkdir(parents=True, exist_ok=True)
        src.rename(saved)


def fetch(repo, items, folder):
    if not os.environ.get("HTTPS_PROXY") or os.environ.get("CODEX_SKILL_PROXY_CHECKED") != "1":
        raise ValueError("请从一键部署入口验证代理")
    revision = CONFIG["revisions"][repo]
    url = f"https://github.com/{repo}.git"
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", NO_PROXY="", GIT_LFS_SKIP_SMUDGE="1",
               GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0=f"http.{url}.proxy",
               GIT_CONFIG_VALUE_0=os.environ["HTTPS_PROXY"])
    def verify():
        # The launcher checked the proxy. Reject a changed or unreachable proxy on retry.
        code = """. ./tools/lib/github_proxy_guard.ps1
$previous=$env:HTTPS_PROXY
if (!(Assert-GitHubProxy -Quiet).Success -or $env:HTTPS_PROXY -cne $previous) {exit 1}"""
        check = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", code],
                               cwd=ROOT, capture_output=True, timeout=25)
        if check.returncode:
            raise ValueError("代理变化或不可用，停止下载")

    def git(*args):
        def run():
            result = subprocess.run(
                ["git", "-c", "core.longpaths=true", "-c", "http.lowSpeedLimit=512",
                 "-c", "http.lowSpeedTime=60", *args], cwd=folder, env=env, capture_output=True, check=True)
            return result.stdout.strip()
        try:
            return retry_read(run, verify) if args[0] in ("fetch", "checkout") else run()
        except subprocess.SubprocessError as exc:
            if re.search(r"git_dir.{0,2} too big|filename too long", str(getattr(exc, "stderr", "")), re.I):
                raise ValueError("Git 临时路径过长。请在当前终端指定较短的本机 TEMP 和 TMP 后重试。") from None
            raise ValueError(f"获取 {repo} 失败（{args[0]}），请检查代理和仓库版本") from None
    git("init", "-q")
    git("remote", "add", "origin", url)
    git("fetch", "--quiet", "--depth=1", "--filter=blob:none", "origin", revision)
    paths = {x["sourcePath"] for x in items}
    if repo == "HKUDS/CLI-Anything":
        paths.update(["cli-anything-plugin", "docs/PREVIEW_PROTOCOL.md"])
    if repo == "Graphify-Labs/graphify":
        paths = {"graphify/skill-codex.md", "graphify/skills/codex/references"}
    if repo == "blader/humanizer":
        git("sparse-checkout", "set", "--no-cone", "/SKILL.md", "/LICENSE", "/agents/")
    elif "." not in paths:
        git("sparse-checkout", "set", "--no-cone", *("/" + p for p in sorted(paths)))
    for line in git("ls-tree", "-rz", revision).split(b"\0"):
        if line.startswith((b"120000 ", b"160000 ")):
            path = line.split(b"\t", 1)[1].decode("utf8")
            if any(p == "." or path == p or path.startswith(p + "/") for p in paths):
                raise ValueError(f"来源包含链接或子模块：{repo}")
    git("checkout", "--quiet", "--detach", revision)
    if git("rev-parse", "HEAD").decode() != revision:
        raise ValueError(f"版本不匹配：{repo}")


def stage(item, source, target):
    n = item["name"]
    if item["type"] == "entry":
        body = item["instruction"]
        if n == "openmontage":
            base = Path(os.getenv("CODEX_DESIGN_LOCAL") or ROOT.parent / "Codex_Design_Local")
            body += "\n\n本机项目路径为 " + str(base / "技能/OpenMontage")
        target.mkdir()
        (target / "SKILL.md").write_bytes(
            f"---\nname: {n}\ndescription: {item['description']}\n---\n\n{body}\n".encode())
    elif n == "graphify":
        shutil.copytree(source / "graphify/skills/codex/references", target / "references")
        shutil.copy2(source / "graphify/skill-codex.md", target / "SKILL.md")
    else:
        root = source / item["sourcePath"]
        def ignore(directory, names):
            skip = {".git", "__pycache__", "node_modules"}
            if n == "humanizer" and Path(directory) == root:
                skip.update(set(names) - {"SKILL.md", "LICENSE", "agents"})
            return skip
        shutil.copytree(root, target, ignore=ignore)
        if n == "cli-anything":
            plugin = source / "cli-anything-plugin"
            for path in ("commands", "guides"):
                shutil.copytree(plugin / path, target / "references" / path)
            for path in ("repl_skin.py", "preview_bundle.py", "skill_generator.py"):
                shutil.copy2(plugin / path, target / "scripts" / path)
            shutil.copytree(plugin / "templates", target / "scripts/templates")
            shutil.copy2(plugin / "HARNESS.md", target / "references")
            shutil.copy2(plugin / "LICENSE", target)
            (target / "references/docs").mkdir()
            shutil.copy2(source / "docs/PREVIEW_PROTOCOL.md", target / "references/docs")
    expected = {target / sub / "SKILL.md" for sub in entries(item)}
    if set(target.rglob("SKILL.md")) != expected:
        raise ValueError(f"上游入口清单不符：{n}")
    configure(target, item, "stage")


def install(missing):
    groups = {}
    for item in missing:
        groups.setdefault(item.get("repository"), []).append(item)
    def group(pair):
        repo, items = pair
        print("准备", repo or "本地兼容入口", flush=True)
        try:
            with cli_tempdir() as source:
                if repo:
                    fetch(repo, items, source)
                for item in items:
                    dst = safe(DEST / item["name"])
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    with tempfile.TemporaryDirectory(dir=dst.parent) as work:
                        target = Path(work) / "package"
                        stage(item, disk_path(source), target)
                        if os.path.lexists(dst):
                            raise ValueError(f"保留已有目录：{dst}")
                        target.rename(dst)
        except (OSError, ValueError) as error:
            print("失败", repo, error, flush=True)
            return f"{repo or '兼容入口'}：{error}"

    with ThreadPoolExecutor(max_workers=4) as pool:
        failures = list(filter(None, pool.map(group, groups.items())))
    if failures:
        raise ValueError("\n".join(failures))


def sync(mode):
    ids = validate()
    safe(DEST)
    migrate(mode)
    missing = []
    for item in ITEMS:
        dst = safe(DEST / item["name"])
        if not dst.exists():
            if item["type"] == "snapshot":
                raise ValueError("缺少自研技能：" + item["name"])
            missing.append(item)
        else:
            configure(dst, item, mode)
    if missing:
        if mode == "check":
            raise ValueError("缺少技能：" + ", ".join(x["name"] for x in missing))
        if any(x["type"] == "github" for x in missing) and not os.getenv("CODEX_SKILL_PROXY_CHECKED"):
            return 3
        install(missing)
    for item in ITEMS:
        configure(DEST / item["name"], item, "check")
    print(f"受管技能 {len(ids)} 项，自动 {len(AUTO)} 项，手动 {len(ids - AUTO)} 项。")
    if BACKUP.exists():
        print("备份目录", BACKUP)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        if sys.argv[1:] not in (["check"], ["apply"]):
            raise ValueError("使用 check 或 apply")
        sys.exit(sync(sys.argv[1]))
    except (KeyError, ValueError, OSError) as exc:
        sys.exit(str(exc))
