"""Exercise the real fast-forward code against a disposable file-only remote."""
from offline_lab import Lab, put


class RestoreTests(Lab):
    def setUp(self):
        super().setUp()
        self.copy("tools/lib/git_network.ps1")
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

    def test_clone_preflight(self):
        put(self.repo/"tools/path.ps1", r"""
$ErrorActionPreference='Stop'
. ./tools/lib/git_network.ps1
if (!(Test-GitClonePath ('D:/' + ('x'*206)))) { throw 'short path' }
if (Test-GitClonePath ('D:/' + ([string][char]0x4e2d)*69)) { throw 'UTF-8 length' }
if (!(Test-GitClonePath 'folder/../repo' -ProjectPath 'D:/base')) { throw 'relative' }
function Assert-GitHubProxy { @{Success=$true} }
function git.exe {
    $global:LASTEXITCODE=0
    if ('remote' -in $args) { return 'offline' }
    $script:attempts++
    $global:LASTEXITCODE=128
    Write-Error "fatal: '`$GIT_DIR' too big curl 18"
}
$script:attempts=0
try { Invoke-GitRead -ProjectPath $pwd.Path -Action clone -GitArgs @('origin','dest') }
catch { if ($_.Exception.Message -notmatch 'core.longpaths=true') { throw }; $caught=$true }
if (!$caught -or $script:attempts -ne 1) { throw 'path failures must not retry' }
""")
        self.ps("path")

    def test_network_retry_and_stop(self):
        put(self.repo/"tools/retry.ps1", r"""
$ErrorActionPreference='Stop'
. ./tools/lib/git_network.ps1
function Start-Sleep($Seconds) { $script:delays += "$Seconds" }
function Assert-GitHubProxy {
    $script:checks++
    return @{Success=($script:checks -ne $script:deny)}
}
function git.exe {
    $global:LASTEXITCODE=0
    if ('remote' -in $args) { return 'offline' }
    $script:calls++
    if ($script:calls -le $script:failures) {
        $global:LASTEXITCODE=128
        Write-Error $script:reason
    } else { 'ready' }
}
function Test-Case($message,$limit,$denyAt,$expected,$sleeps,$success) {
    $script:calls=0; $script:checks=0; $script:delays=''
    $script:reason=$message; $script:failures=$limit; $script:deny=$denyAt
    try {
        $result=Invoke-GitRead -ProjectPath $pwd.Path -Action ls-remote -GitArgs @('origin') -Quiet
        $ok=($result -ceq 'ready')
    } catch { $ok=$false }
    if ($ok -ne $success -or $script:calls -ne $expected -or $script:delays -ne $sleeps -or
        $script:checks -ne ($expected + [int]($denyAt -gt 0))) { throw "unexpected retry: $message $script:calls $script:checks $script:delays" }
}
Test-Case 'schannel: failed to receive handshake, SSL/TLS connection failed' 2 0 3 '12' $true
Test-Case 'The requested URL returned error: 503' 5 0 3 '12' $false
Test-Case 'curl 18 transfer closed with outstanding read data remaining' 2 0 3 '12' $true
Test-Case 'curl 18 Transferred a partial file' 5 0 3 '12' $false
Test-Case 'curl 18 HTTP/2 403' 2 0 1 '' $false
Test-Case 'curl 180 unrelated error' 2 0 1 '' $false
Test-Case 'curl 56 Recv failure: Connection was reset' 2 0 3 '12' $true
Test-Case 'certificate error: Connection was reset' 2 0 1 '' $false
Test-Case 'Connection reset by peer' 2 2 1 '1' $false
Test-Case 'curl 28 Operation too slow. Less than 512 bytes/sec transferred the last 60 seconds' 2 0 3 '12' $true
Test-Case 'CONNECT tunnel failed, response 502' 2 0 3 '12' $true
Test-Case 'schannel: server closed abruptly (missing close_notify)' 2 0 3 '12' $true
Test-Case 'CONNECT tunnel failed, response 407; connection reset' 2 0 1 '' $false
Test-Case 'Authentication failed' 2 0 1 '' $false
Test-Case 'certificate failed to receive handshake' 2 0 1 '' $false
Test-Case 'repository not found' 2 0 1 '' $false
""")
        self.ps("retry")
