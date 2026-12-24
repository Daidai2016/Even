"""Machine-local MCP discovery. Only Codex configuration is edited, never plugin caches."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import winreg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from local_mcp import PS, configured_token, handshake, processes, read_servers, save

ADOBE = "adobe_illustrator"
AUTH = "ADOBE_ILLUSTRATOR_MCP_BEARER_TOKEN"
NAMES = (ADOBE, "snow-shot", "node_repl", "cua_repl", "infinite-canvas")
URL = re.compile(r"http://(?:localhost|127\.0\.0\.1):(\d{1,5})/v1/mcp/?")


def desktop_paths():
    script = """
    [Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
    $app = Get-AppxPackage -Name OpenAI.Codex -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($app.InstallLocation) { Join-Path $app.InstallLocation 'app/resources/codex.exe' }
    Get-Process -Name snow_shot,snow-shot-mcp -ErrorAction SilentlyContinue |
        Where-Object Path | Select-Object -ExpandProperty Path -Unique
    """
    result = subprocess.run([PS, "-NoProfile", "-Command", script], capture_output=True, timeout=15)
    return [Path(line) for line in result.stdout.decode("utf8").splitlines() if line]


def snow_candidates(paths):
    for path in paths:
        if path.name.lower() in ("snow_shot.exe", "snow-shot-mcp.exe"):
            yield path.with_name("snow-shot-mcp.exe")
    key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(root, key, 0, winreg.KEY_READ | view) as parent:
                    for i in range(winreg.QueryInfoKey(parent)[0]):
                        try:
                            with winreg.OpenKey(parent, winreg.EnumKey(parent, i)) as sub:
                                name = winreg.QueryValueEx(sub, "DisplayName")[0]
                                if re.match(r"(?i)^snow[ -]?shot\b", name):
                                    base = Path(winreg.QueryValueEx(sub, "InstallLocation")[0])
                                    yield base / "bin/snow-shot-mcp.exe"
                                    yield base / "snow-shot-mcp.exe"
                        except OSError:
                            continue
            except OSError:
                continue
    for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if os.environ.get(var):
            for folder in ("SnowShot", "Programs/SnowShot"):
                yield Path(os.environ[var]) / folder / "bin/snow-shot-mcp.exe"
    found = shutil.which("snow-shot-mcp.exe")
    if found:
        yield Path(found)


def local_file(path):
    return path.is_absolute() and not path.drive.startswith("\\\\") and path.is_file()


def node_bin(paths, servers):
    for cli in paths + [Path(os.getenv("CODEX_APP_RUNTIME_CLI_PATH", ""))]:
        if cli.name.lower() == "codex.exe" and local_file(cli):
            yield cli.parent / "cua_node/bin"
    for name in ("cua_repl", "node_repl"):
        exe = Path(servers.get(name, {}).get("transport", {}).get("command", ""))
        if exe.name.lower() == "node_repl.exe" and local_file(exe):
            yield exe.parent


def runtime_ready(folder):
    return (local_file(folder / "node_repl.exe") and local_file(folder / "node.exe")
            and (folder / "node_modules").is_dir())


def put(text, section, key, value):
    """Change one simple string field, preserving unrelated TOML and comments."""
    nl = "\r\n" if "\r\n" in text else "\n"
    header = "[mcp_servers." + section + "]"
    field = key + " = " + json.dumps(str(value), ensure_ascii=False)
    match = re.search(r"(?m)^[ \t]*" + re.escape(header) + r"[ \t]*(?:#[^\r\n]*)?(?:\r?\n|$)", text)
    if not match:
        return text.rstrip("\r\n") + nl * 2 + header + nl + field + nl
    tail = text[match.end():]
    end = re.search(r"(?m)^[ \t]*\[", tail)
    body = tail[:end.start()] if end else tail
    pattern = r"(?m)^[ \t]*" + re.escape(key) + r"""[ \t]*=[ \t]*(?:'(?:[^'\r\n]*)'|"(?:\\.|[^"\\\r\n])*")(?=[ \t]*(?:#.*)?\r?$)"""
    updated, count = re.subn(pattern, lambda _: field, body)
    if not count:
        updated = ("" if match[0].endswith("\n") else nl) + field + nl + body
    return text[:match.end()] + updated + tail[len(body):]


def illustrator(tr, ports):
    old = URL.fullmatch(tr.get("url", ""))
    if tr and (not old or any(v for k, v in tr.items() if "headers" in k)):
        return "custom", "自定义连接，保留原设置", {}
    variable = tr.get("bearer_token_env_var") or AUTH
    token = configured_token(variable)
    if not token:
        return "missing", "缺少本机 Illustrator 认证变量", {}
    if old and int(old[1]) in ports:
        port = int(old[1])
    elif len(ports) == 1:
        port = next(iter(ports))
    else:
        return "fault" if tr else "missing", "未找到唯一的 Illustrator 本机监听端口", {}
    result = handshake(ADOBE, port, token)
    if not result:
        if getattr(result, "reason", "") == "unauthorized":
            return "fault", f"认证令牌无效（401），请在 Illustrator 重新生成并更新 {variable}", {}
        return "fault", "初始化握手失败，请检查端口、认证及 Illustrator MCP 开关", {}
    url = tr["url"] if old and int(old[1]) == port else f"http://127.0.0.1:{port}/v1/mcp"
    return "ok", f"本机端口 {port} 认证握手通过", {"url": url, "bearer_token_env_var": variable}


def stdio(name, tr, paths, servers):
    current = Path(tr.get("command", ""))
    if tr and tr.get("type") != "stdio":
        return "custom", "保留自定义连接", {}
    if name == "snow-shot":
        if tr and current.name.lower() != "snow-shot-mcp.exe":
            return "custom", "保留自定义启动命令", {}
        exe = current if local_file(current) else next((x for x in snow_candidates(paths) if local_file(x)), None)
        if not exe:
            return "fault" if tr else "missing", "未找到 Snow Shot MCP 程序", {}
        return "ok", "启动程序存在", {"command": str(exe) if exe != current else tr["command"]}
    if tr and current.name.lower() != "node_repl.exe":
        return "custom", "保留自定义启动命令", {}
    env = tr.get("env") or {}
    if name == "cua_repl":
        if not tr:
            return "missing", "未加载统一电脑操作插件的 MCP", {}
        if not local_file(current) or not local_file(Path(env.get("NODE_REPL_NODE_PATH", ""))):
            return "fault", "CUA 启动程序或 Node 运行时失效，请更新 Codex 桌面版", {}
        return "ok", "插件入口和 Node 运行时存在", {}
    folder = next((x for x in node_bin(paths, servers) if runtime_ready(x)), None)
    if not folder:
        return "fault" if tr else "missing", "未找到桌面版 Node REPL 运行时", {}
    if tr and local_file(current) and current.parent != folder and current.parent.parent.name != "cua_node":
        return "custom", "保留自定义 Node REPL", {}
    fields = {"command": str(folder / "node_repl.exe"), "env.NODE_REPL_NODE_PATH": str(folder / "node.exe"),
              "env.NODE_REPL_NODE_MODULE_DIRS": str(folder / "node_modules")}
    # Never copy session pipes, approval settings or trust lists from another profile.
    if tr and current.parent != folder and current.parent.parent.name == "cua_node":
        old = current.parent
        if Path(env.get("CODEX_CLI_PATH", "")) == old.parent.parent / "codex.exe":
            fields["env.CODEX_CLI_PATH"] = str(folder.parent.parent / "codex.exe")
        trusted = env.get("NODE_REPL_TRUSTED_CODE_PATHS", "").split(";")
        if any(Path(x) == old / "node_modules" for x in trusted):
            fields["env.NODE_REPL_TRUSTED_CODE_PATHS"] = ";".join(
                str(folder / "node_modules") if Path(x) == old / "node_modules" else x for x in trusted)
    return "ok", "启动程序、Node 和模块目录存在", fields


def evaluate(name, servers, paths, ports):
    item = servers.get(name, {})
    if item.get("enabled") is False:
        return "disabled", "已明确停用，保留设置", {}
    tr = item.get("transport", {})
    if name == ADOBE:
        if tr and tr.get("type") != "streamable_http":
            return "custom", "保留自定义连接", {}
        return illustrator(tr, ports)
    if tr.get("cwd") and not Path(tr["cwd"]).is_dir():
        return "fault", "启动工作目录不存在", {}
    if name == "infinite-canvas":
        if not tr:
            return "missing", "未加载 Infinite Canvas 插件的 MCP", {}
        if not shutil.which("node.exe") or not shutil.which("npx.cmd"):
            return "fault", "缺少 Node.js 或 npx", {}
        command = Path(tr.get("command", ""))
        if command.is_absolute() and not local_file(command):
            return "fault", "画布启动程序不存在", {}
        if command.name.lower() not in ("npx", "npx.cmd") or "mcp" not in tr.get("args", []):
            return "custom", "保留自定义画布命令", {}
        return "ok", "插件入口、Node.js 和 npx 存在", {}
    return stdio(name, tr, paths, servers)


def value(item, key):
    tr = item.get("transport", {})
    return (tr.get("env") or {}).get(key[4:]) if key.startswith("env.") else tr.get(key)


def main(mode):
    cli = shutil.which("codex.cmd") or shutil.which("codex.exe")
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").absolute()
    config = home / "config.toml"
    if config.resolve() != config:
        raise ValueError("linked config")
    before = config.read_bytes() if config.exists() else b""
    text = before.decode("utf8")
    servers = read_servers(cli, NAMES)
    paths, ports = desktop_paths(), processes("illustrator")["illustrator"]
    changes, results = {}, {}
    for name in NAMES:
        state, detail, fields = evaluate(name, servers, paths, ports)
        for key, target in fields.items():
            if value(servers.get(name, {}), key) == target:
                continue
            changes[name, key] = target
            if mode != "apply":
                state, detail = ("fault" if name in servers else "missing"), "需运行菜单 2 更新本机配置"
                continue
            section = name + (".env" if key.startswith("env.") else "")
            text = put(text, section, key.split(".")[-1], target)
        results[name] = {"state": state, "detail": detail}

    def verify():
        loaded = read_servers(cli, NAMES)
        for (name, key), target in changes.items():
            if not loaded[name]["enabled"] or value(loaded[name], key) != target:
                raise ValueError("readback failed")

    if changes and mode == "apply":
        save(config, before, text.encode("utf8"), verify)
        print("已更新并复查：" + ", ".join(sorted({name for name, _ in changes})))
    if mode == "audit":
        print(json.dumps(results))
        return 0
    labels = {"missing": "缺少配置", "fault": "运行故障", "ok": "通过", "custom": "自定义", "disabled": "停用"}
    for name, info in results.items():
        print(f"[{labels[info['state']]}] {name}：{info['detail']}")
    return int(any(x["state"] in ("fault", "missing") for x in results.values()) and mode == "check")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    try:
        if sys.argv[1:] not in (["check"], ["apply"], ["audit"]):
            sys.exit(2)
        sys.exit(main(sys.argv[1]))
    except Exception:
        sys.exit("桌面 MCP 检查失败，请检查本机应用和 Codex 配置。")
