"""Exchange only the Skill desk's two preference fields, without checking out a branch."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import uuid

LIB = Path(__file__).resolve().parent
ROOT = LIB.parents[1]
sys.path.insert(0, str(LIB))
import skill_reference as reference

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
    return subprocess.run(["git", *args], cwd=ROOT, input=data, capture_output=True,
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
    return subprocess.run(["git", *args], cwd=ROOT, env=env, check=True, capture_output=True,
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


class Exchange(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def reply(self, status, body=b'{}'):
        self.send_response(status)
        self.send_header("Access-Control-Allow-Origin", "null")
        self.send_header("Access-Control-Allow-Methods", "POST")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def valid(self):
        return (self.headers.get("Host") == self.server.host and self.headers.get("Origin") == "null"
                and self.path in (self.server.route, self.server.route + "/saved"))

    def do_OPTIONS(self):
        self.reply(200 if self.valid() else 403)

    def do_POST(self):
        server = self.server
        if not self.valid() or self.headers.get("Content-Type") != "application/json":
            self.reply(403)
            return
        if self.path.endswith("/saved"):
            if server.merged:
                server.finished = True
            self.reply(200 if server.finished else 409)
            return
        if server.merged:
            self.reply(409)
            return
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 < size <= LIMIT:
                raise ValueError("请求大小异常。")
            local = validate(json.loads(self.rfile.read(size)), server.allowed)
            state, changed = server.exchange(local)
            server.merged = True
            server.deadline = time.monotonic() + 20
            server.changed = changed
            self.reply(200, encode(state))
        except Exception as exc:
            server.error = str(exc) if type(exc) is ValueError else "偏好交换失败。"
            self.reply(500)


def replace_page(page, before, after):
    with tempfile.NamedTemporaryFile(dir=page.parent, suffix=".tmp", delete=False) as f:
        pending = Path(f.name)
        f.write(after)
    try:
        if page.read_bytes() != before:
            raise ValueError("速查表已被其他进程更新，停止交换。")
        pending.replace(page)
    finally:
        pending.unlink(missing_ok=True)


def exchange(page, launch, operation=sync):
    # Keep the same file URL as the desktop shortcut to reach its existing localStorage.
    # Only a fresh build from the trusted template may initiate a loopback exchange.
    if page.resolve() != page:
        raise ValueError("速查表路径异常。")
    original = page.read_bytes()
    expected, _ = reference.build(Path.home() / ".codex")
    if original != expected or original.count(b"const syncEndpoint='';") != 1:
        raise ValueError("请先更新速查表。")
    entries = json.loads(original.split(b"const items=", 1)[1].split(b", cats=", 1)[0])
    with HTTPServer(("127.0.0.1", 0), Exchange) as server:
        server.host = "127.0.0.1:" + str(server.server_port)
        server.route = "/" + uuid.uuid4().hex
        server.allowed = {"/".join((x["m"], x["s"], x["n"])) if x["v"] else x["s"] + "/" + x["n"] + "/" for x in entries}
        server.exchange = operation
        server.timeout = 1
        server.deadline = time.monotonic() + 75
        server.merged = server.finished = False
        server.error = None
        origin = "http://" + server.host
        active = original.replace(b"img-src data:", ("connect-src " + origin + ";img-src data:").encode(), 1)
        active = active.replace(b"const syncEndpoint='';", ("const syncEndpoint='" + origin + server.route + "';").encode())
        replace_page(page, original, active)
        try:
            launch(str(page))
            while not server.finished and not server.error and time.monotonic() < server.deadline:
                server.handle_request()
        finally:
            replace_page(page, active, original)
        if not server.finished:
            raise ValueError(server.error or "未收到保存确认，请用默认浏览器打开速查表并允许本机连接后重试。")
        return server.changed


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    try:
        if any(os.getenv(k) for k in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE")):
            raise ValueError("请在标准工作区同步。")
        if git("branch", "--show-current") != b"main" or git("status", "--porcelain"):
            raise ValueError("请在干净的 main 工作区同步。")
        subprocess.run([sys.executable, "-I", "-B", str(LIB / "repository_guard.py"), "check-hooks"],
                       cwd=ROOT, check=True, capture_output=True)
        print("正在打开速查表同步收藏和重要程度，请等待浏览器确认。", flush=True)
        updated = exchange(reference.PAGE, os.startfile)
        print("偏好同步完成。" + ("已更新 skill-preferences 分支。" if updated else "远程无需更新。"))
    except Exception as exc:
        print("偏好同步未完成：" + (str(exc) if type(exc) is ValueError else type(exc).__name__))
        sys.exit(1)
