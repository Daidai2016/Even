"""Exercise the real marketplace routing without network or plugin installation."""
from offline_lab import Lab, put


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
function Invoke-Codex {
    param($Arguments)
    $query = $Arguments -join ' '
    Add-Content calls.txt $query
    switch ($query) {
        'plugin list --marketplace local --json' {
            if ($env:FAIL_LOCAL) { throw 'local failure' }
            return '{"installed":[{"pluginId":"one@local"}]}'
        }
        'plugin list --marketplace openai-curated-remote --json' {
            if ($env:ONLINE -and (!$env:PARTIAL -or $script:retried)) {
                return '{"installed":[{"pluginId":"sample@openai-curated-remote"}]}'
            }
            if ($env:PARTIAL) { $script:retried = $true; return '{"installed":[]}' }
            throw [TimeoutException]::new('timeout')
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
