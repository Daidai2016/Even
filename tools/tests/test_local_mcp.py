"""Use synthetic app settings and listeners. No live user config or credentials."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
from unittest.mock import patch

from offline_lab import Lab, ROOT, put

spec = importlib.util.spec_from_file_location("local_mcp", ROOT / "tools/lib/local_mcp.py")
mcp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mcp)


class LocalMcp(Lab):
    def setUp(self):
        super().setUp()
        self.home = self.lab / "profile"
        self.cfg = self.home / "config.toml"
        self.home.mkdir()
        self.qitu = put(self.lab / "Qitu/settings.json", json.dumps({
            "mcp": {"port": 31002, "enabled": True, "token": "fixture-only"}}))
        self.ports = {"eagle": {31001, 31003}, "qitu": {31002}}
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        # Avoid clearing and restoring unrelated empty Git variables on Windows.
        env = dict(os.environ, CODEX_HOME=str(self.home), APPDATA=str(self.lab))
        self.stack.enter_context(patch.object(os, "environ", env))
        self.stack.enter_context(patch.object(mcp, "processes", return_value=self.ports))
        self.stack.enter_context(patch.object(mcp, "configured_token", return_value="fixture-only"))
        self.probe = self.stack.enter_context(patch.object(mcp, "handshake", side_effect=self.check))
        self.stack.enter_context(patch.object(mcp, "read_servers", side_effect=self.read))
        self.output = self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))

    def check(self, name, port, token=None):
        return (name, port, token) in {("eagle", 31001, None), ("qitu", 31002, "fixture-only")}

    def read(self, cli):
        result = {}
        text = self.cfg.read_text("utf8") if self.cfg.exists() else ""
        for name in mcp.SERVERS:
            header = f"[mcp_servers.{name}]"
            if header not in text:
                continue
            block = text.split(header)[1].split("[")[0]
            tr = {"url": block.split('url = "')[1].split('"')[0]}
            if "bearer_token_env_var" in block:
                tr["bearer_token_env_var"] = mcp.TOKEN_VAR
            result[name] = {"enabled": True, "transport": tr}
        return result

    def test_first_use_readonly_repeat(self):
        self.assertEqual(mcp.main(True), 1)
        self.assertFalse(self.cfg.exists())
        self.assertEqual(mcp.main(False), 0)
        initial = self.cfg.read_bytes()
        self.assertIn(b":31001/mcp", initial)
        self.assertIn(b":31002/mcp", initial)
        self.assertIn(b"QITU_MCP_TOKEN", initial)
        self.assertNotIn(b"fixture-only", initial)
        self.assertNotIn("fixture-only", self.output.getvalue())
        self.assertEqual(mcp.main(True), 0)
        self.assertEqual(mcp.main(False), 0)
        self.assertFalse((self.home / "backups").exists())

    def test_changed_ports_preserve_options_and_backup(self):
        old = (b'[mcp_servers.eagle]\r\nurl = "http://127.0.0.1:32001/mcp" # local\r\n'
               b'startup_timeout_sec = 45\r\n[mcp_servers.qitu]\r\nurl = "http://localhost:32002/mcp"\r\n')
        put(self.cfg, old)
        self.assertEqual(mcp.main(False), 0)
        current = self.cfg.read_bytes()
        self.assertIn(b":31001/mcp", current)
        self.assertIn(b":31002/mcp", current)
        self.assertIn(b"# local\r\nstartup_timeout_sec = 45", current)
        self.assertEqual(next(self.home.glob("backups/*/*/config.toml")).read_bytes(), old)

    def test_unavailable_or_ambiguous(self):
        self.ports["qitu"] = {30000}
        self.probe.side_effect = None
        self.probe.return_value = True
        self.assertEqual(mcp.main(False), 0)
        self.assertFalse(self.cfg.exists())
        self.assertTrue(all(c.args[0] == "eagle" for c in self.probe.call_args_list))
        self.ports["eagle"].clear()
        self.assertEqual(mcp.main(False), 0)
        self.assertFalse(self.cfg.exists())

    def test_custom_and_disabled_preserved(self):
        for url, enabled in [("https://example.invalid/mcp", True), ("http://localhost:31001/mcp", False)]:
            old = {"enabled": enabled, "transport": {"url": url}}
            self.assertIsNone(mcp.discover("eagle", old, {31001}, {})[0])
        self.probe.assert_not_called()

    def test_auth_failure_never_writes(self):
        self.ports["eagle"].clear()
        self.probe.side_effect = None
        self.probe.return_value = False
        self.assertEqual(mcp.main(False), 0)
        self.assertFalse(self.cfg.exists())

    def test_rollback_on_failed_cli_readback(self):
        put(self.cfg, b"# existing")
        with self.assertRaises(ValueError):
            mcp.save(self.cfg, b"# existing", b"# update", lambda: int("bad"))
        self.assertEqual(self.cfg.read_bytes(), b"# existing")

    def test_first_auth_local_only(self):
        with patch.object(mcp, "configured_token", return_value=None), patch.object(mcp.subprocess, "run") as store:
            self.assertEqual(mcp.main(True), 1)
            store.assert_not_called()
            self.assertFalse(self.cfg.exists())
        with patch.object(mcp, "configured_token", side_effect=[None, None, "fixture-only"]), patch.object(mcp.subprocess, "run") as store:
            self.assertEqual(mcp.main(False), 0)
            store.assert_called_once()
            self.assertNotIn("fixture-only", str(store.call_args.args))
            self.assertNotIn("fixture-only", self.cfg.read_text())
            self.assertNotIn("fixture-only", self.output.getvalue())

    def test_do_not_replace_existing_custom_auth(self):
        old = {"enabled": True, "transport": {"url": "http://127.0.0.1:31002/mcp",
                                              "bearer_token_env_var": "MY_QITU_AUTH"}}
        self.assertIsNone(mcp.discover("qitu", old, {31002}, {})[0])
        self.probe.assert_not_called()
