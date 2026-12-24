# Private transport for the Skill preference branch. Windows PowerShell 5.1.
param(
    [Parameter(Mandatory)][ValidateSet('read','push')][string]$Action,
    [ValidatePattern('^[a-f0-9]{40}$')][string]$Revision
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location -LiteralPath $root
. (Join-Path $PSScriptRoot 'github_proxy_guard.ps1')
$env:GIT_TERMINAL_PROMPT = '0'
$ref = 'refs/heads/skill-preferences'
function Confirm-PreferenceRemote {
    $guard = Assert-GitHubProxy -ProjectPath $root -Quiet
    if (!$guard.Success) { exit 10 }
    $target = & git.exe remote get-url origin 2>$null
    if ($LASTEXITCODE -or $target -notmatch '^https://github\.com/Daidai2016/Even(?:\.git)?/?$') { exit 10 }
}
try {
    Confirm-PreferenceRemote
    if ($Action -eq 'push') {
        if (!$Revision) { exit 11 }
        & git.exe push --quiet --no-follow-tags --recurse-submodules=no origin ($Revision + ':' + $ref) 2>$null
        if ($LASTEXITCODE) { exit 12 }
    } else {
        . (Join-Path $PSScriptRoot 'git_network.ps1')
        $head = @(Invoke-GitRead -ProjectPath $root -Action ls-remote -GitArgs @('--heads','origin',$ref) -Quiet)
        if (!$head.Count) { Write-Output 'empty'; exit 0 }
        if ($head.Count -ne 1 -or $head[0] -cnotmatch '^([a-f0-9]{40})\trefs/heads/skill-preferences$') { exit 11 }
        $oid = $Matches[1]
        & git.exe -c core.longpaths=true cat-file -e $oid 2>$null
        if ($LASTEXITCODE) {
            Confirm-PreferenceRemote
            Invoke-GitRead -ProjectPath $root -Action fetch -GitArgs @('--no-write-fetch-head','--quiet','--no-tags','--no-recurse-submodules','origin',$ref) -Quiet
            & git.exe -c core.longpaths=true cat-file -e $oid 2>$null
            if ($LASTEXITCODE) { exit 11 }
        }
        Write-Output $oid
    }
} catch { exit 11 }
