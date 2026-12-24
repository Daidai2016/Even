"""Compare managed snapshots only. Preserve local edits and unmanaged files."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from windows_paths import disk_path

ROOT = Path(__file__).resolve().parents[2]


def digest(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def storage():
    env = os.getenv("CODEX_DESIGN_LOCAL")
    if not env and os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
                env = winreg.QueryValueEx(key, "CODEX_DESIGN_LOCAL")[0]
        except OSError:
            pass
    path = Path(env) if env else ROOT.parent / "Codex_Design_Local"
    if not path.is_absolute() or path.resolve().is_relative_to(ROOT) or ROOT.is_relative_to(path.resolve()):
        raise ValueError("请将本地资源库设在仓库外")
    return disk_path(path)


def safe_child(root, rel):
    if Path(rel).is_absolute() or ".." in Path(rel).parts or ":" in rel:
        raise ValueError("路径越界")
    p = root / rel
    if not disk_path(p).resolve().is_relative_to(disk_path(root).resolve()) or disk_path(p).is_symlink():
        raise ValueError("禁止链接或重定向")
    return disk_path(p)


def managed():
    cfg = json.loads((disk_path(ROOT) / "tools/config/codex_capabilities.json").read_text("utf-8"))
    for item in cfg["skills"]:
        if item["type"] != "snapshot":
            continue
        name = item["name"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name) or item["scope"] not in ("codex", "agents"):
            raise ValueError("Skill 清单无效")
        source = safe_child(ROOT / "AI_Skills", Path(item["sourcePath"]).relative_to("AI_Skills").as_posix())
        dest = safe_child(Path.home() / ("." + item["scope"]) / "skills", name)
        if not (source / "SKILL.md").is_file():
            raise ValueError("缺少来源：" + name)
        yield name, source, dest


def packages(mode):
    write = mode in ("apply", "package")
    state = Path(subprocess.check_output(["git", "-c", "core.longpaths=true", "rev-parse", "--absolute-git-dir"], cwd=ROOT).decode().strip()) / "design-packages.json"
    state = disk_path(state)
    last = json.loads(state.read_text("utf-8")) if state.exists() else {}
    current = {}
    paths = set(subprocess.check_output(
        ["git", "-c", "core.longpaths=true", "ls-files", "-z", "--cached"], cwd=ROOT
    ).decode().split("\0"))
    plans = []
    for source, package in [
        ("AI_Skills/Graphic_Design/skills/", "plugins/codex-design-visuals/skills/"),
        ("AI_Skills/Graphic_Design/references/", "plugins/codex-design-visuals/references/"),
        ("AI_Skills/promote-creative-workflow/", "plugins/codex-design-workflows/skills/promote-creative-workflow/"),
    ]:
        expected = {p[len(source):] for p in paths if p.startswith(source)}
        if not expected:
            raise ValueError("缺少插件来源：" + source)
        folder = safe_child(ROOT, package)
        for file in folder.rglob("*"):
            if file.is_symlink() or (file.is_file() and file.relative_to(folder).as_posix() not in expected):
                raise ValueError("分发目录含额外文件，请检查：" + file.relative_to(disk_path(ROOT)).as_posix())
        for rel in sorted(expected):
            src = safe_child(ROOT, source + rel)
            dst = safe_child(ROOT, package + rel)
            if not src.is_file() or source + rel not in paths:
                raise ValueError("分发副本缺少来源：" + rel)
            data = src.read_bytes()
            current[package + rel] = digest(data)
            if dst.is_file():
                old = dst.read_bytes()
                if digest(old) == digest(data):
                    continue
                if mode == "check":
                    raise ValueError("分发内容不同：" + rel)
                if last.get(package + rel) != digest(old):
                    raise ValueError("保留已修改的分发文件：" + rel)
            else:
                old = None
            plans.append((dst, data, old))
    if not write and (not plans or mode == "report"):
        if plans:
            print("部署时将生成插件文件 %d 个" % len(plans))
        return
    if plans and not write:
        raise ValueError("缺少分发文件：" + plans[0][0].name)
    for dst, data, old in plans:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if (dst.read_bytes() if dst.exists() else None) != old:
            raise ValueError("检测到分发文件并发修改")
        temp = dst.with_name(uuid.uuid4().hex + ".tmp")
        try:
            temp.write_bytes(data)
            temp.replace(dst)
        finally:
            temp.unlink(missing_ok=True)
    if current != last:
        pending = state.with_name(uuid.uuid4().hex + ".tmp")
        pending.write_bytes(json.dumps(current, sort_keys=True).encode())
        pending.replace(state)


def sync(mode):
    packages(mode)
    if mode == "package":
        return False
    local = storage()
    state = local / "备份/技能同步/基线.json"
    last = json.loads(state.read_text("utf-8")) if state.exists() else {}
    new = dict(last)
    changed, conflicts, installed = [], [], []
    backup = state.parent / uuid.uuid4().hex
    for name, source, dest in managed():
        if not (dest / "SKILL.md").is_file():
            if dest.exists():
                conflicts.append(name)
                continue
            installed.append(name)
        # Only copy maintained files, never runtime caches or downloaded models.
        names = subprocess.check_output(["git", "-c", "core.longpaths=true", "ls-files", "-z", "--", source.relative_to(disk_path(ROOT)).as_posix()],
                                        cwd=ROOT).decode().split("\0")
        if source.relative_to(disk_path(ROOT)).as_posix() + "/SKILL.md" not in names:
            raise ValueError("Skill 入口尚未纳入 Git：" + name)
        batch = []
        for entry in filter(None, names):
            rel = (disk_path(ROOT) / entry).relative_to(source).as_posix()
            src = safe_child(source, rel)
            dst = safe_child(dest, rel)
            key = name + "/" + rel
            target = digest(src.read_bytes())
            previous = digest(dst.read_bytes()) if dst.is_file() else None
            if target != previous:
                if dest.exists() and previous != last.get(key):
                    conflicts.append(name)
                batch.append((src, dst, key, previous, target))
        if name in conflicts:
            continue
        changed.extend(batch)
        for entry in filter(None, names):
            rel = (disk_path(ROOT) / entry).relative_to(source).as_posix()
            new[name + "/" + rel] = digest((disk_path(ROOT) / entry).read_bytes())
    if conflicts:
        print("保留本机修改或未知版本：" + "、".join(sorted(set(conflicts))))
    print("自研技能：新增 %d，待更新文件 %d，冲突 %d" %
          (len(installed), sum(x[3] is not None for x in changed), len(set(conflicts))))
    if mode != "apply":
        return (changed or conflicts) and mode == "check"
    if not changed and new == last:
        return bool(conflicts)
    state.parent.mkdir(parents=True, exist_ok=True)
    for src, dst, key, previous, target in changed:
        if previous is not None:
            saved = backup / key
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, saved)
            if digest(saved.read_bytes()) != previous:
                raise ValueError("技能备份校验失败")
    done = []
    try:
        for src, dst, key, previous, target in changed:
            dst.parent.mkdir(parents=True, exist_ok=True)
            temp = dst.with_name("." + uuid.uuid4().hex + ".tmp")
            try:
                shutil.copy2(src, temp)
                actual = digest(dst.read_bytes()) if dst.is_file() else None
                if actual != previous or digest(temp.read_bytes()) != target:
                    raise ValueError("检测到并发修改")
                temp.replace(dst)
                done.append((dst, key, previous, target))
            finally:
                temp.unlink(missing_ok=True)
        pending = state.with_name(uuid.uuid4().hex + ".tmp")
        pending.write_bytes((json.dumps(new, ensure_ascii=False, indent=2) + "\n").encode())
        pending.replace(state)
    except Exception:
        for dst, key, previous, target in reversed(done):
            if dst.is_file() and digest(dst.read_bytes()) == target:
                if previous is None:
                    dst.unlink()
                else:
                    shutil.copy2(backup / key, dst)
        raise
    return bool(conflicts)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["report", "--snapshot"]:
        ROOT = Path(os.environ["GIT_WORK_TREE"]).resolve()
    try:
        sys.exit(int(bool(sync(sys.argv[1]))))
    except Exception as exc:
        print("技能同步中止：" + (str(exc) if isinstance(exc, ValueError) and not isinstance(exc, UnicodeError) else type(exc).__name__))
        sys.exit(1)
