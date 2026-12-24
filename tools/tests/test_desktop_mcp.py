"""Isolated desktop MCP checks. No application services, credentials or real config writes."""
import importlib.util
from pathlib import Path
from unittest.mock import patch

from offline_lab import Lab, ROOT, put

spec = importlib.util.spec_from_file_location("desktop_mcp", ROOT / "tools/lib/desktop_mcp.py")
desktop = importlib.util.module_from_spec(spec)
spec.loader.exec_module(desktop)


class DesktopMcp(Lab):
    def setUp(self):
        super().setUp()
        self.cli = put(self.lab / "新版/resources/codex.exe", "")
        self.bin = self.cli.parent / "cua_node/bin"
        self.node = put(self.bin / "node.exe", "")
        self.repl = put(self.bin / "node_repl.exe", "")
        (self.bin / "node_modules").mkdir()
        self.snow = put(self.lab / "截图/bin/snow-shot-mcp.exe", "")

    def test_snow_paths_and_disabled(self):
        old = {"transport": {"type": "stdio", "command": "X:/old/snow-shot-mcp.exe"}}
        for servers in ({}, {"snow-shot": old}):
            state, _, fields = desktop.evaluate("snow-shot", servers, [self.snow], set())
            self.assertEqual((state, fields["command"]), ("ok", str(self.snow)))
        old["enabled"] = False
        self.assertEqual(desktop.evaluate("snow-shot", servers, [self.snow], set())[0], "disabled")

    def test_node_upgrade_keeps_options(self):
        old = self.lab / "旧版/resources/cua_node/bin"
        item = {"transport": {"type": "stdio", "command": str(old / "node_repl.exe"),
                              "env": {"CODEX_CLI_PATH": str(old.parent.parent / "codex.exe")}}}
        state, _, fields = desktop.evaluate("node_repl", {"node_repl": item}, [self.cli], set())
        self.assertEqual(state, "ok")
        self.assertEqual(fields["command"], str(self.repl))
        self.assertEqual(fields["env.NODE_REPL_NODE_PATH"], str(self.node))
        self.assertEqual(fields["env.CODEX_CLI_PATH"], str(self.cli))
        self.assertNotIn("env.NODE_REPL_TRUSTED_CODE_PATHS", fields)
        text = "[mcp_servers.node_repl]\r\ncommand = 'old' # retain\r\nstartup_timeout_sec = 80\r\n"
        for _ in range(2):
            text = desktop.put(text, "node_repl", "command", fields["command"])
            text = desktop.put(text, "node_repl.env", "NODE_REPL_NODE_PATH", str(self.node))
        self.assertEqual(text.count("command ="), 1)
        self.assertEqual(text.count("NODE_REPL_NODE_PATH ="), 1)
        self.assertIn("# retain\r\nstartup_timeout_sec = 80", text)

    def test_illustrator_requires_app_listener_and_authenticated_response(self):
        tr = {"url": "http://localhost:32001/v1/mcp", "bearer_token_env_var": "LOCAL_ADOBE"}
        with patch.object(desktop, "configured_token", return_value="sample") as token, patch.object(
                desktop, "handshake", return_value=False) as handshake:
            self.assertEqual(desktop.illustrator(tr, {32002, 32003})[0], "fault")
            self.assertEqual(desktop.illustrator({"url": "https://example.invalid"}, {32002})[0], "custom")
            handshake.assert_not_called()
            self.assertEqual(desktop.illustrator(tr, {32002})[0], "fault")
            handshake.return_value = True
            state, _, fields = desktop.illustrator(tr, {32002})
            self.assertEqual(state, "ok")
            self.assertEqual(fields, {"url": "http://127.0.0.1:32002/v1/mcp", "bearer_token_env_var": "LOCAL_ADOBE"})
            token.return_value = None
            self.assertEqual(desktop.illustrator(tr, {32002})[0], "missing")

    def test_illustrator_reports_invalid_token(self):
        class Unauthorized:
            reason = "unauthorized"
            def __bool__(self):
                return False
        tr = {"url": "http://localhost:32002/v1/mcp", "bearer_token_env_var": "LOCAL_ADOBE"}
        with patch.object(desktop, "configured_token", return_value="sample"), patch.object(
                desktop, "handshake", return_value=Unauthorized()):
            state, detail, _ = desktop.illustrator(tr, {32002})
            self.assertEqual(state, "fault")
            self.assertIn("401", detail)
            self.assertIn("LOCAL_ADOBE", detail)

    def test_providers_missing_broken_and_ready(self):
        self.assertNotIn("codex_app", desktop.NAMES)
        for name in ("cua_repl", "infinite-canvas"):
            self.assertEqual(desktop.evaluate(name, {}, [], set())[0], "missing")
        canvas = {"infinite-canvas": {"transport": {"command": "npx", "args": ["-y", "fixture", "mcp"]}}}
        with patch.object(desktop.shutil, "which", return_value=None):
            self.assertEqual(desktop.evaluate("infinite-canvas", canvas, [], set())[0], "fault")
        with patch.object(desktop.shutil, "which", return_value="available"):
            self.assertEqual(desktop.evaluate("infinite-canvas", canvas, [], set())[0], "ok")
        cua = {"cua_repl": {"transport": {"type": "stdio", "command": str(self.repl),
                                          "env": {"NODE_REPL_NODE_PATH": str(self.node)}}}}
        self.assertEqual(desktop.evaluate("cua_repl", cua, [], set())[0], "ok")
        self.node.unlink()
        self.assertEqual(desktop.evaluate("cua_repl", cua, [], set())[0], "fault")

    def test_menu_one_categories(self):
        body = (ROOT / "tools/environment_check_v2.5.1.ps1").read_text("utf-8-sig")
        status = body[body.index("    function Add-McpStatus"):body.index("    $servers = @()", body.index("    function Add-McpStatus"))]
        stub = r"""
function Add-Report { param($Text); if ($Text -match '系统默认禁用') { 'default-off' } else { 'off' } }
function Add-Status { param($Name,$Value,$Status); "$Name $Status" }
$desktopAudit = @{snow=@{state='missing'}; broken=@{state='fault'}; good=@{state='ok'}}
Add-McpStatus @{name='codex_app';enabled=$false}
Add-McpStatus @{name='other';enabled=$false}
foreach ($name in 'snow','broken','good') { Add-McpStatus @{name=$name;enabled=$true} }
"""
        put(self.repo / "tools/status.ps1", (status + stub).encode("utf-8-sig"))
        self.assertEqual(self.ps("status").splitlines(), [b"default-off", b"off", b"snow Warning",
                                                          b"broken Failure", b"good Success"])

    def test_provider_activation_and_repeat(self):
        self.copy("tools/lib/codex_cli.ps1")
        put(self.repo / "tools/lib/github_proxy_guard.ps1",
            "function Test-GitHubProxyGuard { @{Success=$true} }")
        script = (ROOT / "tools/sync_codex_capabilities.ps1").read_text("utf-8-sig")
        script = script.split("try {\n    $script:PowerShellExe")[0]
        stub = r"""
function Get-CodexVersionResult { @{Success=$true;Path='fake'} }
$selected = @('infinite-canvas@infinite-canvas-local','unified-computer-use@openai-bundled')
$active = @{}
function Invoke-Codex {
    param($Arguments)
    if ($Arguments[1] -eq 'add') {
        if ($Arguments[2] -notin $selected) { throw 'Unexpected plugin' }
        Add-Content calls.txt $Arguments[2]
        if (!$env:LAB_IGNORE) { $active[$Arguments[2]] = $true }
        return
    }
    $rows = foreach ($id in $selected) {
        if ($id.EndsWith('@' + $Arguments[3])) { @{pluginId=$id;enabled=[bool]$active[$id]} }
    }
    @{installed=@($rows)} | ConvertTo-Json -Compress
}
$manifest = @{repositoryPlugins=@();managedPlugins=$selected}
Sync-Plugins $manifest
Sync-Plugins $manifest
"""
        put(self.repo / "tools/providers.ps1", (script + stub).encode("utf-8-sig"))
        self.ps("providers", "-CheckOnly", ok=False)
        calls = self.repo / "calls.txt"
        self.assertFalse(calls.exists())
        self.ps("providers")
        self.assertEqual(calls.read_text().splitlines(), [
            "infinite-canvas@infinite-canvas-local", "unified-computer-use@openai-bundled"])
        self.ps("providers", env=dict(self.env, LAB_IGNORE="1"), ok=False)
