"""Discover local Eagle and Qitu MCP endpoints. Never serialize bearer values to Codex config."""
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid
import winreg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from windows_paths import disk_path

class HandshakeResult:
    """Boolean-like handshake outcome with an optional machine-readable reason."""
    def __init__(self, ok, reason=""):
        self.ok = bool(ok)
        self.reason = reason
    def __bool__(self):
        return self.ok


SERVERS = ("eagle", "qitu")
TOKEN_VAR = "QITU_MCP_TOKEN"
ENDPOINT = re.compile(r"http://(?:127\.0\.0\.1|localhost):(\d{1,5})/mcp/?")
PS = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"


def processes(app="assets"):
    # Only inspect loopback listeners belonging to the selected applications.
    names = ("illustrator",) if app == "illustrator" else SERVERS
    script = """
    $ErrorActionPreference = 'Stop'
    $apps = @{}
    foreach ($p in Get-Process -Name $argsNames -ErrorAction SilentlyContinue) {
        if ($p.Path -and (Split-Path $p.Path -Leaf) -eq ($p.ProcessName + '.exe')) {
            $apps[$p.Id] = $p.ProcessName.ToLowerInvariant()
        }
    }
    foreach ($c in Get-NetTCPConnection -State Listen) {
        if ($c.LocalAddress -eq '127.0.0.1' -and $apps.ContainsKey([int]$c.OwningProcess)) {
            "$($apps[[int]$c.OwningProcess]) $($c.LocalPort)"
        }
    }
    """
    script = script.replace("$argsNames", ",".join(names))
    raw = subprocess.check_output([PS, "-NoProfile", "-Command", script], stderr=subprocess.DEVNULL, timeout=15)
    ports = {name: set() for name in names}
    for line in raw.decode("ascii").splitlines():
        name, port = line.split()
        ports[name].add(int(port))
    return ports


def handshake(name, port, token=None):
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if token:
            headers["Authorization"] = "Bearer " + token
        params = {"protocolVersion": "2025-03-26", "capabilities": {},
                  "clientInfo": {"name": "codex-design-check", "version": "1.0"}}
        path = "/v1/mcp" if name == "adobe_illustrator" else "/mcp"
        client.request("POST", path, json.dumps({"jsonrpc": "2.0", "id": 1,
                       "method": "initialize", "params": params}), headers)
        response = client.getresponse()
        if response.status != 200:
            return HandshakeResult(False, "unauthorized" if response.status == 401 else "")
        if "text/event-stream" in response.getheader("Content-Type", ""):
            for _ in range(16):
                line = response.readline(65536)
                if line.startswith(b"data:"):
                    body = line[5:]
                    break
            else:
                return False
        else:
            body = response.read(65536)
        message = json.loads(body)
        server = message["result"]["serverInfo"]["name"].lower()
        if message["id"] != 1 or not message["result"]["protocolVersion"]:
            return False
        if name == "adobe_illustrator":
            return HandshakeResult(server == "adobe illustrator")
        return HandshakeResult(server == "qitu" if name == "qitu" else server == "mcp server" or "eagle" in server)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException):
        return False
    finally:
        client.close()


def configured_token(variable=TOKEN_VAR):
    # An existing terminal may not yet have inherited a newly set user variable.
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, _ = winreg.QueryValueEx(key, variable)
            if value:
                return value
    except FileNotFoundError:
        pass
    return os.environ.get(variable)


def discover(name, current, ports, settings):
    transport = current.get("transport", {})
    prior = ENDPOINT.fullmatch(transport.get("url") or "")
    var = transport.get("bearer_token_env_var")
    if current and (not prior or not current.get("enabled") or
                    any(v for k, v in transport.items() if "headers" in k) or
                    (var and (name != "qitu" or var != TOKEN_VAR))):
        return None, "保留自定义或已停用的配置"
    if not ports:
        return None, "未发现应用监听，请启动应用及其 MCP 服务后重跑菜单 2"
    if name == "eagle":
        if prior and int(prior[1]) in ports and handshake(name, int(prior[1])):
            return (transport["url"], None), ""
        valid = [p for p in sorted(ports) if handshake(name, p)]
        if len(valid) != 1:
            return None, "未确认唯一的 Eagle MCP 服务，请检查 Eagle MCP 插件"
        return (f"http://127.0.0.1:{valid[0]}/mcp", None), ""
    port = settings.get("port")
    if not settings.get("enabled") or type(port) is not int or port not in ports:
        return None, "Qitu 设置与本机监听不匹配，请检查 MCP 开关及端口"
    token = configured_token() or settings.get("token")
    if not token or not handshake(name, port, token):
        return None, "认证或握手失败，请核对本机 QITU_MCP_TOKEN 和 Qitu 设置"
    url = transport["url"] if prior and int(prior[1]) == port else f"http://127.0.0.1:{port}/mcp"
    return (url, token), ""


def edit(text, name, url, exists):
    # Preserve unrelated sections, comments, timeouts, line endings and other local overrides.
    nl = "\r\n" if "\r\n" in text else "\n"
    field = f'bearer_token_env_var = "{TOKEN_VAR}"' if name == "qitu" else ""
    header = f"[mcp_servers.{name}]"
    if not exists:
        return text + (nl if text else "") + header + nl + f'url = "{url}"' + nl + (field + nl if field else "")
    match = re.search(r"(?m)^[ \t]*" + re.escape(header) + r"[ \t]*(?:#.*)?\r?\n", text)
    if not match:
        raise ValueError("custom section")
    rest = text[match.end():]
    end = re.search(r"(?m)^[ \t]*\[", rest)
    block = rest[:end.start()] if end else rest
    updated, n = re.subn(r"""(?m)^([ \t]*url[ \t]*=[ \t]*)["'][^"'\r\n]*["']""",
                         lambda m: m[1] + '"' + url + '"', block)
    if n != 1:
        raise ValueError("custom URL")
    if field and not re.search(r"(?m)^[ \t]*bearer_token_env_var[ \t]*=", block):
        updated = field + nl + updated
    return text[:match.end()] + updated + rest[len(block):]


def read_servers(cli, names=SERVERS):
    raw = subprocess.check_output([cli, "mcp", "list", "--json"], stderr=subprocess.DEVNULL, timeout=20)
    return {item["name"]: item for item in json.loads(raw) if item["name"] in names}


def save(path, before, after, verify):
    if path.resolve() != path.absolute():
        raise ValueError("linked configuration")
    path = disk_path(path)
    key = uuid.uuid4().hex
    backup = path.parent / "backups/local-mcp" / key / "config.toml"
    if backup.resolve() != backup.absolute():
        raise ValueError("linked backup")
    if path.exists():
        backup.parent.mkdir(parents=True)
        shutil.copy2(path, backup)
        if backup.read_bytes() != before:
            raise ValueError("backup mismatch")
    tmp = path.with_name(key + ".tmp")
    try:
        tmp.write_bytes(after)
        if (path.read_bytes() if path.exists() else b"") != before:
            raise ValueError("changed concurrently")
        tmp.replace(path)
        try:
            verify()
        except Exception:
            if path.read_bytes() == after:
                tmp.write_bytes(before)
                tmp.replace(path)
            raise
    finally:
        tmp.unlink(missing_ok=True)


def main(check):
    cli = shutil.which("codex.cmd") or shutil.which("codex.exe")
    config = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").absolute() / "config.toml"
    if config.resolve() != config:
        raise ValueError("linked configuration")
    before = config.read_bytes() if config.exists() else b""
    text = before.decode("utf8")
    current = read_servers(cli)
    ports = processes()
    settings = Path(os.environ["APPDATA"]) / "Qitu/settings.json"
    try:
        qitu = json.loads(settings.read_text("utf-8-sig")).get("mcp", {})
    except (OSError, ValueError):
        qitu = {}
    changes = {}
    pending_token = None
    for name in SERVERS:
        old = current.get(name, {})
        target, reason = discover(name, old, ports[name], qitu)
        if not target:
            print(f"[提示] {name}：{reason}，未改动。")
            continue
        url, token = target
        tr = old.get("transport", {})
        if token and not configured_token():
            if check:
                print("qitu：待配置本机认证变量。")
                return 1
            pending_token = token
        if tr.get("url") != url or (token and not tr.get("bearer_token_env_var")):
            text = edit(text, name, url, bool(old))
            changes[name] = url
        print(f"{name}：本机 MCP 握手通过。")
    if pending_token:
        env = dict(os.environ, QITU_MCP_TOKEN=pending_token)
        subprocess.run([PS, "-NoProfile", "-Command",
                        "$ErrorActionPreference='Stop'; [Environment]::SetEnvironmentVariable("
                        "'QITU_MCP_TOKEN',$env:QITU_MCP_TOKEN,'User')"],
                       env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=10, check=True)
        if configured_token() != pending_token:
            raise ValueError("credential was not persisted")
        print("qitu：已配置当前用户的认证变量，请重新打开 Codex。")
    if not changes:
        return 0
    if check:
        print("本机 MCP 配置待更新。")
        return 1

    def verify():
        loaded = read_servers(cli)
        for name, url in changes.items():
            tr = loaded[name]["transport"]
            if tr["url"] != url or (name == "qitu" and tr["bearer_token_env_var"] != TOKEN_VAR):
                raise ValueError("readback failed")

    save(config, before, text.encode("utf8"), verify)
    print("已更新并复查本机 MCP 配置：" + ", ".join(changes))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    try:
        if sys.argv[1:] not in (["check"], ["apply"]):
            sys.exit(2)
        sys.exit(main(sys.argv[1:] == ["check"]))
    except Exception:
        sys.exit("本机 MCP 同步失败，请检查应用、Codex CLI 及本机配置。")
