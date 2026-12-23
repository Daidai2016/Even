"""Read the account's installed plugins without fetching the entire catalog."""
import json
import subprocess
import sys
import threading

MARKET = "openai-curated-remote"


def installed(result):
    # An unreachable backend can return local markets only, with no RPC error.
    markets = [m for m in result["marketplaces"] if m["name"] == MARKET]
    if len(markets) != 1 or markets[0]["path"] is not None:
        raise ValueError("remote market unavailable")
    plugins = markets[0]["plugins"]
    if not isinstance(plugins, list):
        raise ValueError("invalid remote list")
    ids = []
    for item in plugins:
        if item["installed"] is False:
            continue
        if (item["installed"] is not True or not item.get("remotePluginId")
                or item["id"] != item["name"] + "@" + MARKET):
            raise ValueError("invalid remote plugin")
        ids.append({"pluginId": item["id"], "enabled": item["enabled"]})
    return {"installed": ids}


def query(cli):
    # Keep stdin open until the server has answered. Discard unrelated notifications.
    proc = subprocess.Popen([cli, "app-server"], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def stop():
        if proc.poll() is None:
            # npm launchers spawn node and the CLI. Stop only this invocation's tree.
            subprocess.run(["taskkill.exe", "/PID", str(proc.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def send(**message):
        proc.stdin.write(json.dumps(message).encode() + b"\n")
        proc.stdin.flush()

    def reply(request):
        for line in proc.stdout:
            message = json.loads(line)
            if message.get("id") == request and "method" not in message:
                return message["result"]
        raise EOFError

    timer = threading.Timer(30, stop)
    timer.start()
    try:
        send(id=1, method="initialize", params={
            "clientInfo": {"name": "codex_design", "version": "1.0"},
            "capabilities": {"experimentalApi": True}})
        reply(1)
        send(method="initialized")
        send(id=2, method="plugin/installed", params={})
        return installed(reply(2))
    finally:
        timer.cancel()
        try:
            proc.stdin.close()
            proc.wait(timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            stop()
        proc.stdout.close()


if __name__ == "__main__":
    try:
        print(json.dumps(query(sys.argv[1])))
    except (OSError, ValueError, KeyError, TypeError, EOFError, AttributeError):
        sys.exit(1)
