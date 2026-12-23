"""Exercise the real marketplace routing without network or plugin installation."""
import runpy
import unittest
from offline_lab import Lab, ROOT, put


class RemoteList(unittest.TestCase):
    def setUp(self):
        self.read = runpy.run_path(str(ROOT / "tools/lib/remote_plugins.py"))["installed"]
        self.market = {"name": "openai-curated-remote", "path": None, "plugins": []}

    def test_no_remote_response_is_not_an_empty_account(self):
        with self.assertRaises(ValueError):
            self.read({"marketplaces": [{"name": "local"}], "marketplaceLoadErrors": []})
        self.assertEqual(self.read({"marketplaces": [self.market]}), {"installed": []})

    def test_only_confirmed_remote_entries(self):
        item = {"name": "sample", "id": "sample@openai-curated-remote", "installed": True, "enabled": False}
        self.market["plugins"] = [item, {"installed": False}]
        with self.assertRaises(ValueError):
            self.read({"marketplaces": [self.market]})
        item["remotePluginId"] = "example"
        self.assertEqual(self.read({"marketplaces": [self.market]}),
                         {"installed": [{"pluginId": item["id"], "enabled": False}]})


class PluginSync(Lab):
    def setUp(self):
        super().setUp()
        ps = self.copy("tools/sync_codex_capabilities.ps1")
        source = ps.read_text("utf-8-sig").split("try {\n    $script:PowerShellExe")[0]
        self.copy("tools/lib/codex_cli.ps1")
        self.env["CODEX_HOME"] = str(self.lab / "codex")
        self.cache = self.lab / "codex/plugins/cache/openai-curated-remote/sample"
        self.marker = put(self.cache / ".codex-remote-plugin-install.json",
                          '{"remote_plugin_id":"example"}')
        self.manifest = put(self.cache / "1.0/.codex-plugin/plugin.json",
                            '{"name":"sample","version":"1.0"}')
        ps.write_text(source + r"""
function Get-CodexVersionResult { @{Success=$true; Path='fake'} }
function Invoke-ChildScript {}
function Read-RemoteInstalledPlugins {
    Add-Content calls.txt 'openai-curated-remote'
    if ($env:ONLINE -and (!$env:PARTIAL -or $script:retried)) {
        return '{"installed":[{"pluginId":"sample@openai-curated-remote"}]}'
    }
    if ($env:PARTIAL) { $script:retried = $true; return '{"installed":[]}' }
    throw [TimeoutException]::new('timeout')
}
function Invoke-Codex {
    param($Arguments)
    $query = $Arguments -join ' '
    Add-Content calls.txt $query
    switch ($query) {
        'plugin list --marketplace local --json' {
            if ($env:FAIL_LOCAL) { throw 'local failure' }
            return '{"installed":[{"pluginId":"one@local"}]}'
        }
        default { throw 'unexpected query' }
    }
}
Sync-Plugins ([pscustomobject]@{repositoryPlugins=@(); managedPlugins=@('one@local','sample@openai-curated-remote')})
""", encoding="utf-8-sig")

    def test_timeout(self):
        self.ps("sync_codex_capabilities")
        self.assertNotIn("add", (self.repo / "calls.txt").read_text())
        self.marker.unlink()
        self.ps("sync_codex_capabilities", ok=False)

    def test_wrong_manifest(self):
        put(self.manifest, '{"name":"other","version":"1.0"}')
        self.ps("sync_codex_capabilities", "-CheckOnly", ok=False)

    def test_local_failure(self):
        self.env["FAIL_LOCAL"] = "1"
        self.ps("sync_codex_capabilities", ok=False)

    def test_online_retry(self):
        self.marker.unlink()
        self.env.update(ONLINE="1", PARTIAL="1")
        self.ps("sync_codex_capabilities", "-CheckOnly")
        self.assertEqual((self.repo / "calls.txt").read_text().count("openai-curated-remote"), 2)


class EnvironmentPlugins(Lab):
    def setUp(self):
        super().setUp()
        self.copy("tools/lib/codex_cli.ps1")
        put(self.repo / "tools/config/codex_capabilities.json",
            '{"managedPlugins":["sample@openai-curated-remote"]}')
        body = (ROOT / "tools/environment_check_v2.5.1.ps1").read_text("utf-8-sig")
        checks = body[body.index("    $InstalledPlugins = @()"):body.index('    Add-Report "插件授权')]
        put(self.repo / "tools/report.ps1", (r'''param([switch]$NoPause, [switch]$SkipRemoteCheck)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/lib/codex_cli.ps1"
$CodexVersion = @{Success=$true; Path='fake'}
$ProjectPath = $PSScriptRoot
function Add-Report { param($Text) }
function Add-Status {
    param($Name,$Value,$Status)
    if ($Name -eq '远程插件') { "remote $Status $Value" }
    if ($Name -eq '项目工作流插件') { "project $Status" }
    if ($Name -like '插件安装*') { "total $Value" }
}
function Read-CodexListJson {
    param($Query)
    switch ($Query -join ' ') {
        'plugin marketplace list --json' { return '{"marketplaces":[{"name":"codex-design"},{"name":"openai-curated-remote"}]}' }
        'plugin list --marketplace codex-design --json' {
            return '{"installed":[{"pluginId":"codex-design-workflows@codex-design","enabled":true}]}'
        }
        default { throw 'unexpected CLI query' }
    }
}
function Read-RemoteInstalledPlugins {
    Add-Content calls.txt 'remote'
    if ($env:OFFLINE) { throw 'offline' }
    return '{"installed":[{"pluginId":"sample@openai-curated-remote","enabled":true}]}'
}
''' + checks).encode("utf-8-sig"))

    def test_account_and_project(self):
        output = self.ps("report")
        self.assertIn(b"1/1", output)
        self.assertIn(b"total 2 ", output)
        self.assertIn(b"project Success", output)
        self.assertEqual((self.repo / "calls.txt").read_text().splitlines(), ["remote"])

    def test_offline_preserves_local_checks(self):
        self.env["OFFLINE"] = "1"
        output = self.ps("report")
        self.assertNotIn(b"1/1", output)
        self.assertIn(b"remote Warning", output)
        self.assertIn(b"project Success", output)

    def test_skip_account(self):
        self.ps("report", "-SkipRemoteCheck")
        self.assertFalse((self.repo / "calls.txt").exists())


class ProjectPluginActivation(Lab):
    """Run the installer against a local CLI double, including post-install verification."""

    def setUp(self):
        super().setUp()
        self.copy("tools/install_codex_design_plugin.ps1")
        put(self.repo / "tools/lib/managed_skills.py", "")
        self.name = "codex-design-visuals"
        put(self.repo / f"plugins/{self.name}/.codex-plugin/plugin.json", '{"version":"1.0"}')
        self.state = put(self.repo / "state.txt", "disabled")
        self.calls = put(self.repo / "calls.txt", "")
        put(self.repo / "tools/lib/codex_cli.ps1", r"""
function Get-CodexVersionResult { @{Success=$true;Path="$PSScriptRoot/fake.ps1"} }
function Read-CodexListJson {
    param($CliPath, $Folder, $Query)
    switch ($Query -join ' ') {
        'plugin marketplace list --json' { return '{"marketplaces":[{"name":"codex-design"}]}' }
        'plugin list --marketplace codex-design --json' {
            $state = Get-Content state.txt
            if ($state -eq 'absent') { return '{"installed":[]}' }
            $item = @{pluginId='codex-design-visuals@codex-design'; enabled=($state -eq 'enabled')
                      version=$(if ($state -eq 'old') {'0.9'} else {'1.0'})}
            return (@{installed=@($item)} | ConvertTo-Json -Compress)
        }
        default { throw 'unexpected operation' }
    }
}
""")
        put(self.repo / "tools/lib/fake.ps1", r"""
Add-Content calls.txt ($args -join ' ')
if (!$env:LAB_NO_CHANGE) { Set-Content state.txt 'enabled' }
exit 0
""")

    def run_installer(self, *args, **kw):
        self.ps("install_codex_design_plugin", "-PluginName", self.name, *args, **kw)

    def test_disabled_check_only(self):
        self.run_installer("-CheckOnly", ok=False)
        self.assertEqual(self.calls.read_bytes(), b"")
        self.assertEqual(self.state.read_text(), "disabled")

    def test_reenable_and_repeat(self):
        self.run_installer()
        self.run_installer()
        self.run_installer("-CheckOnly")
        self.assertEqual(self.calls.read_text().splitlines(),
                         ["plugin add codex-design-visuals@codex-design --json"])

    def test_missing_and_upgrade(self):
        for state in ("absent", "old"):
            put(self.state, state)
            put(self.calls, "")
            self.run_installer()
            actions = [line.split()[1] for line in self.calls.read_text().splitlines()]
            self.assertEqual(actions, ["remove", "add"] if state == "old" else ["add"])

    def test_success_exit_without_activation_fails(self):
        self.env["LAB_NO_CHANGE"] = "1"
        self.run_installer(ok=False)
