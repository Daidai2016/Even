"""Exchange only the Skill desk's two preference fields, without checking out a branch."""
from contextlib import contextmanager
import json
import msvcrt
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

LIB = Path(__file__).resolve().parent
ROOT = LIB.parents[1]

FILE = "preferences.json"
LIMIT = 1024 * 1024
KEY = re.compile(r"(?:(?:全局|系统)/[\w.-]{1,160}/|[\w.-]{1,120}/[\w.-]{1,120}/[\w.-]{1,160})")


def encode(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def validate(data, allowed=None):
    if not isinstance(data, dict) or set(data) != {"stars", "ranks"}:
        raise ValueError("偏好文件结构异常。")
    for field, records in data.items():
        if not isinstance(records, dict):
            raise ValueError("偏好格式异常。")
        for key, pair in records.items():
            if not KEY.fullmatch(key) or (allowed is not None and key not in allowed):
                raise ValueError("偏好包含未知入口。")
            if not isinstance(pair, list) or len(pair) != 2:
                raise ValueError("偏好记录格式异常。")
            stamp, value = pair
            if type(stamp) is not int or not 1 <= stamp <= int(time.time() * 1000) + 86400000:
                raise ValueError("偏好时间异常，请核对系统时钟。")
            if field == "stars":
                if type(value) is not bool:
                    raise ValueError("收藏格式异常。")
            elif type(value) is not int or value not in (0, 1, 2, 3):
                raise ValueError("重要程度格式异常。")
    if len(encode(data)) > LIMIT:
        raise ValueError("偏好文件过大。")
    return data


def merge(left, right):
    # Timestamp 1 is reserved for legacy browser values. Keep explicit removals.
    merged = {}
    for field in ("stars", "ranks"):
        a, b = left[field], right[field]
        merged[field] = {k: max(a.get(k, []), b.get(k, [])) for k in a.keys() | b.keys()}
    return validate(merged)


def git(*args, data=None):
    return subprocess.run(["git", "-c", "core.longpaths=true", *args], cwd=ROOT, input=data, capture_output=True,
                          timeout=60, check=True).stdout.strip()


def remote(action, *args):
    proc = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                           "-File", str(LIB / "skill_preferences_remote.ps1"), action, *args],
                          cwd=ROOT, capture_output=True, timeout=100)
    if proc.returncode == 10:
        raise ValueError("代理或仓库地址检查未通过，禁止直连。")
    if proc.returncode:
        if action == "push":
            return False
        raise ValueError("偏好分支读取失败，请检查网络和仓库权限。")
    if action == "push":
        return True
    result = proc.stdout.strip()
    if result == b"empty":
        return None
    if not re.fullmatch(rb"[a-f0-9]{40}", result):
        raise ValueError("无法确认偏好分支。")
    return result.decode()


def read_state(oid):
    if not oid:
        return {"stars": {}, "ranks": {}}
    if not re.fullmatch(rb"100644 blob [a-f0-9]{40}\tpreferences\.json", git("ls-tree", oid)):
        raise ValueError("同名分支包含其他文件，未改动远程。")
    path = oid + ":" + FILE
    if int(git("cat-file", "-s", path)) > LIMIT:
        raise ValueError("远程偏好文件过大。")
    return validate(json.loads(git("show", path)))


def commit_state(state, parent):
    # The root is unrelated to main. No working files, staging area or personal
    # Git author metadata are included in this branch.
    blob = git("hash-object", "-w", "--stdin", data=encode(validate(state)))
    tree = git("mktree", data=b"100644 blob " + blob + b"\tpreferences.json\n").decode()
    args = ["commit-tree", tree, "-m", "Sync Skill preferences"]
    if parent:
        args.extend(["-p", parent])
    env = dict(os.environ)
    for role in ("AUTHOR", "COMMITTER"):
        env["GIT_" + role + "_NAME"] = "Skill preferences"
        env["GIT_" + role + "_EMAIL"] = "skills@localhost.invalid"
    return subprocess.run(["git", "-c", "core.longpaths=true", *args], cwd=ROOT, env=env, check=True, capture_output=True,
                          timeout=30).stdout.strip().decode()


def sync(local, transport=remote):
    validate(local)
    parent = transport("read")
    for attempt in range(3):
        existing = read_state(parent)
        state = merge(local, existing)
        if state == existing:
            return state, False
        revision = commit_state(state, parent)
        transport("push", revision)
        latest = transport("read")
        if latest == revision:
            return state, True
        if not latest or latest == parent:
            raise ValueError("偏好未能推送，请检查写入权限和网络。")
        # A concurrent push won. Merge its latest tree and use a normal fast-forward push.
        parent = latest
    raise ValueError("多台电脑同时更新，请稍后重试。")


@contextmanager
def locked():
    folder = ROOT / ".local"
    folder.mkdir(exist_ok=True)
    path = folder / "skill-preferences.json"
    lock = folder / "skill-preferences.lock"
    if any(p.resolve() != p for p in (folder, path, lock)):
        raise ValueError("本地偏好路径不能是链接。")
    # Windows releases the byte-range lock even if the process exits unexpectedly.
    with lock.open("a+b") as stream:
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        try:
            yield path
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def load_file(path):
    if not path.exists():
        return read_state(None)
    if path.stat().st_size > LIMIT:
        raise ValueError("本地偏好文件过大。")
    try:
        return validate(json.loads(path.read_bytes()))
    except (ValueError, TypeError) as exc:
        raise ValueError("本地偏好文件无效，已保留原件。") from exc


def store_file(path, state):
    content = encode(validate(state))
    if path.exists() and path.read_bytes() == content:
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix="skill-preferences-", suffix=".tmp",
                                     delete=False) as stream:
        pending = Path(stream.name)
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def edit(delta=None, allowed=None):
    with locked() as path:
        current = load_file(path)
        if delta is not None:
            validate(delta, allowed)
            now = time.time_ns() // 1_000_000
            for field, records in delta.items():
                for key, (_, value) in records.items():
                    prior = current[field].get(key, [0])[0]
                    current[field][key] = [max(now, prior + 1), value]
        store_file(path, current)
        return current


def sync_file(transport=remote):
    # Do not hold a file lock during Git operations. Keep any intervening edits.
    state, changed = sync(edit(), transport)
    with locked() as path:
        merged = merge(load_file(path), state)
        store_file(path, merged)
    return changed, merged != state


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    try:
        if any(os.getenv(k) for k in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE")):
            raise ValueError("请在标准工作区同步。")
        if git("branch", "--show-current") != b"main" or git("status", "--porcelain"):
            raise ValueError("请在干净的 main 工作区同步。")
        subprocess.run([sys.executable, "-I", "-B", str(LIB / "repository_guard.py"), "check-hooks"],
                       cwd=ROOT, check=True, capture_output=True)
        print("正在同步本地文件中的收藏和重要程度。", flush=True)
        updated, pending = sync_file()
        print("偏好同步完成。" + ("已更新 skill-preferences 分支。" if updated else "远程无需更新。"))
        if pending:
            print("同步期间的新修改已保存在本机，下次同步时上传。")
    except Exception as exc:
        print("偏好同步未完成：" + (str(exc) if type(exc) is ValueError else type(exc).__name__))
        sys.exit(1)
