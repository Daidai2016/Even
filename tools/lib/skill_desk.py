"""Serve the Skill desk on loopback. No Git operations are exposed to browsers."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skill_preferences as prefs
import skill_reference as reference


class Desk(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def reply(self, status, data=b"{}", mime="application/json"):
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'; base-uri 'none'")
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def valid(self):
        return self.headers.get("Host") == self.server.host

    def do_GET(self):
        if not self.valid():
            return self.reply(403)
        if self.path == self.server.route:
            self.server.touch()
            return self.reply(200, self.server.page, "text/html")
        if self.path != self.server.route + "preferences":
            return self.reply(404)
        self.preferences()

    def do_POST(self):
        if (not self.valid() or self.path != self.server.route + "preferences"
                or self.headers.get("Origin") != "http://" + self.server.host
                or self.headers.get("Content-Type") != "application/json"):
            return self.reply(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= prefs.LIMIT:
                return self.reply(413)
            body = self.rfile.read(size)
            if len(body) != size:
                return self.reply(400)
            delta = prefs.validate(json.loads(body), self.server.allowed)
        except (ValueError, TypeError, RecursionError):
            return self.reply(400)
        self.preferences(delta)

    def preferences(self, delta=None):
        self.server.touch()
        try:
            state = prefs.edit(delta, self.server.allowed)
        except (ValueError, OSError):
            return self.reply(500)
        self.reply(200, prefs.encode(state))


class Server(ThreadingHTTPServer):
    def __init__(self, page):
        entries = json.loads(page.split(b"const items=", 1)[1].split(b", cats=", 1)[0])
        self.allowed = {"/".join((x["m"], x["s"], x["n"])) if x["v"]
                        else x["s"] + "/" + x["n"] + "/" for x in entries}
        super().__init__(("127.0.0.1", 0), Desk)
        self.host = "127.0.0.1:" + str(self.server_port)
        self.route = "/" + uuid.uuid4().hex + "/"
        self.page = page
        self.timeout = 2
        self.touch()

    def touch(self):
        self.deadline = time.monotonic() + 600


if __name__ == "__main__":
    page, _ = reference.build(Path.home() / ".codex")
    with Server(page) as server:
        os.startfile("http://" + server.host + server.route)
        while time.monotonic() < server.deadline:
            server.handle_request()
