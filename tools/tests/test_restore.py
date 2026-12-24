"""Exercise the real fast-forward code against a disposable file-only remote."""
from offline_lab import Lab, put


class RestoreTests(Lab):
    def setUp(self):
        super().setUp()
        lib = self.copy("tools/lib/workstation_restore.ps1")
        body = lib.read_text("utf-8-sig")
        # Replace the HTTPS origin contract only in the offline copy.
        rule = r"^https://github\.com/Daidai2016/codex-mcp(?:\.git)?$"
        self.assertIn(rule, body)
        lib.write_text(body.replace(rule, r"^file://"), encoding="utf-8-sig")
        put(self.repo/"tools/lib/github_proxy_guard.ps1",
            "function Assert-GitHubProxy { @{ Success = !$env:LAB_BLOCK } }")
        put(self.repo/"tools/update.ps1", """
$ErrorActionPreference='Stop'
. ./tools/lib/workstation_restore.ps1
Update-McpCheckout $env:LAB_ROOT
""")
        self.remote = self.lab/"origin"
        self.git("clone","-q","--bare",str(self.repo),str(self.remote))
        self.git("remote","add","origin",self.remote.as_uri())
        self.dest = self.lab/"mcp clone"
        self.git("clone","-q",self.remote.as_uri(),str(self.dest))
        self.env["LAB_ROOT"]=str(self.dest)

    def test_fast_forward_repeat_dirty_and_diverged(self):
        put(self.repo/"new.txt","revision")
        self.commit("published")
        self.git("push","origin","main")
        self.ps("update", env=dict(self.env,LAB_BLOCK="1"), ok=False)
        self.assertFalse((self.dest/"new.txt").exists())
        self.ps("update")
        self.ps("update")
        self.assertEqual((self.dest/"new.txt").read_text(),"revision")
        put(self.dest/"user.txt","keep")
        self.ps("update",ok=False)
        self.commit("local",cwd=self.dest)
        self.ps("update",ok=False)
        put(self.repo/"new.txt","incoming")
        self.commit("incoming")
        self.git("push","origin","main")
        self.ps("update",ok=False)
        self.assertEqual((self.dest/"new.txt").read_text(),"revision")
        self.assertEqual((self.dest/"user.txt").read_text(),"keep")

    def test_zip_and_preflight_failure_block_installs(self):
        put(self.repo/"tools/git_sync.ps1", "exit 6")
        put(self.repo/"tools/preflight.ps1", """
$ErrorActionPreference='Stop'
. ./tools/lib/workstation_restore.ps1
function Test-BasePackage($Id) { return $false }
function Install-BasePackage($Id,$Root) { Add-Content calls.txt $Id; throw "unexpected install" }
Initialize-WorkstationBase $env:LAB_ROOT
""")
        for root in (self.repo/"tools", self.repo):
            self.ps("preflight", env=dict(self.env, LAB_ROOT=str(root)), ok=False)
            self.assertFalse((self.repo/"calls.txt").exists())

    def test_package_plan(self):
        put(self.repo/"tools/git_sync.ps1", 'if ("-CheckOnly" -notin $args -or "-WithMcp" -notin $args) {exit 1}')

        put(self.repo/"tools/base.ps1", """
$ErrorActionPreference='Stop'
. ./tools/lib/workstation_restore.ps1
$installed=@{}
function Test-BasePackage($Id) { return ($Id -eq 'Git.Git' -or $installed.ContainsKey($Id)) }
function Install-BasePackage($Id,$Root) { $installed[$Id]=$true; Add-Content calls.txt $Id }
Initialize-WorkstationBase $PWD.Path
Initialize-WorkstationBase $PWD.Path
""")
        self.ps("base")
        self.assertEqual((self.repo/"calls.txt").read_text().splitlines(),[
            "GitHub.GitLFS","OpenJS.NodeJS.LTS","Microsoft.VisualStudioCode","OpenAI.Codex","Python.Python.3.13"])
