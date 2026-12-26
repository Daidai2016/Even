# Codex Design GitHub 安全发布 V2.2.3
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location -LiteralPath $root
[Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
[Console]::InputEncoding = [Console]::OutputEncoding
$env:GIT_TERMINAL_PROMPT = '0'
. (Join-Path $PSScriptRoot 'lib\github_proxy_guard.ps1')

. (Join-Path $PSScriptRoot 'lib\git_network.ps1')

function Invoke-PublishRemote {
    param([string[]]$GitArgs)
    $guard = Assert-GitHubProxy -ProjectPath $root
    if (!$guard.Success) { throw '代理检查未通过。' }
    $target = & git.exe remote get-url origin
    if ($LASTEXITCODE -or $target -cne $script:originUrl) { throw '远程地址发生变化。' }
    if ($GitArgs[0] -eq 'fetch') {
        Invoke-GitRead -ProjectPath $root -Action fetch -GitArgs ($GitArgs | Select-Object -Skip 1)
        return
    }
    & git.exe -c core.longpaths=true @GitArgs 2>$null
    if ($LASTEXITCODE) { throw '远程操作失败，请核对网络、权限和远程状态。' }
}

function Get-PublishRevision {
    param([string]$Ref)
    $oid = & git.exe -c core.longpaths=true rev-parse --verify $Ref
    if ($LASTEXITCODE -or $oid -notmatch '^[a-f0-9]{40,64}$') { throw '无法读取提交。' }
    return $oid
}

try {
    if ($env:GIT_INDEX_FILE -or $env:GIT_DIR -or $env:GIT_WORK_TREE) { throw '请从标准工作区发布。' }
    $branch = & git.exe -c core.longpaths=true branch --show-current
    if ($LASTEXITCODE -or !$branch) { throw '当前没有可发布的分支。' }
    $originUrl = & git.exe remote get-url origin 2>$null
    if ($LASTEXITCODE -or !$originUrl) { throw '缺少 origin。' }
    $gitDir = & git.exe -c core.longpaths=true rev-parse --absolute-git-dir
    if ($LASTEXITCODE) { throw '无法识别 Git 仓库。' }
    $receipt = Join-Path $gitDir ("publish-" + [guid]::NewGuid().ToString('N'))
    $remoteRef = "refs/remotes/origin/$branch"
    $fetchArgs = @('fetch','--quiet','--no-tags','origin',("refs/heads/$branch" + ':' + $remoteRef))
    Write-Host "安全发布 V2.2.3  origin/$branch"
    Invoke-PublishRemote -GitArgs $fetchArgs
    $base = Get-PublishRevision $remoteRef
    & python.exe -I -B -X utf8 (Join-Path $PSScriptRoot 'lib\publish_scope.py') $branch $base $receipt
    if ($LASTEXITCODE) { throw '发布准备未完成，未推送。' }
    if (!(Test-Path -LiteralPath $receipt)) { exit 0 }
    $approved = (Get-Content -LiteralPath $receipt -Raw -Encoding UTF8).Trim()
    Invoke-PublishRemote -GitArgs $fetchArgs
    if ((Get-PublishRevision $remoteRef) -cne $base -or
        (Get-PublishRevision "refs/heads/$branch") -cne $approved -or
        (Get-PublishRevision HEAD) -cne $approved) { throw '本地或远程分支已变化，请重新核对。' }
    Invoke-PublishRemote -GitArgs @('push','--quiet','--no-follow-tags','origin',("$approved"+":refs/heads/$branch"))
    Invoke-PublishRemote -GitArgs $fetchArgs
    if ((Get-PublishRevision $remoteRef) -cne $approved) { throw '远程结果与预期不符。' }
    Write-Host "已验证 origin/$branch 与确认的提交一致。"
    & git.exe -c core.longpaths=true -c core.quotepath=false status --short
} catch {
    Write-Host "发布停止。$($_.Exception.Message)" -ForegroundColor Red
    exit 1
} finally {
    if ($receipt -and (Test-Path -LiteralPath $receipt -PathType Leaf)) {
        Remove-Item -LiteralPath $receipt
    }
}
