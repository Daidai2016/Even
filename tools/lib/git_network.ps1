# Windows PowerShell 5.1. Only retry read operations. Never print raw Git diagnostics.
function Test-TransientGitError {
    param([string]$Message)
    if ($Message -match 'certificate|cert_|untrusted|revocation|authentication|permission denied|access denied|not found|could not read username|(?:error: |HTTP/\S+ |HTTP |connect tunnel failed, response )(401|403|404|407)\b') { return $false }
    return $Message -match 'failed to receive handshake|connection (?:was )?(reset|aborted|timed out)|operation timed out|(?:curl 28 )?operation too slow\b|schannel: server closed abruptly \(missing close_notify\)|connect tunnel failed, response (502|503|504)\b|timeout was reached|could not resolve (host|proxy)|failed to connect|early EOF|unexpected disconnect|empty reply from server|HTTP/2 stream .*not closed cleanly|(?:error: |HTTP/\S+ |HTTP )(408|429|500|502|503|504)\b'
}

function Invoke-GitRead {
    param(
        [string]$ProjectPath,
        [ValidateSet('ls-remote','fetch','clone')][string]$Action,
        [string[]]$GitArgs,
        [string]$RemoteUrl,
        [switch]$Quiet
    )
    $origin = & git.exe -C $ProjectPath remote get-url origin 2>$null
    if ($LASTEXITCODE -or !$origin) { throw '未找到 origin。' }
    $options = @('-C',$ProjectPath,'-c','core.longpaths=true')
    if ($RemoteUrl) { $options += '--config-env=http.proxy=HTTPS_PROXY' }
    for ($attempt=1; $attempt -le 3; $attempt++) {
        if (!(Assert-GitHubProxy -ProjectPath $ProjectPath -Quiet).Success) { throw '代理检查未通过，已停止网络操作。' }
        $current = & git.exe -C $ProjectPath remote get-url origin 2>$null
        if ($LASTEXITCODE -or $current -cne $origin) { throw '远程地址发生变化。' }
        if ($RemoteUrl) {
            $actual = & git.exe -C $ProjectPath ls-remote --get-url $RemoteUrl
            if ($LASTEXITCODE -or $actual -cne $RemoteUrl) { throw '远程地址被重写。' }
        }
        $before = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            $lines = @(& git.exe @options $Action @GitArgs 2>&1)
            $code = $LASTEXITCODE
        } finally { $ErrorActionPreference = $before }
        if (!$code) {
            if ($Action -eq 'ls-remote') { $lines | Where-Object { $_ -is [string] } }
            return
        }
        if ($attempt -eq 3 -or !(Test-TransientGitError -Message ($lines -join ' '))) { break }
        if ($Action -eq 'clone' -and (Test-Path -LiteralPath $GitArgs[-1])) {
            throw '克隆目标已存在，保留现场，不重试。'
        }
        if (!$Quiet) { Write-Host "Git 网络暂时中断，$attempt 秒后重试（第 $($attempt+1)/3 次）。" -ForegroundColor Yellow }
        Start-Sleep -Seconds $attempt
    }
    throw "Git $Action 未完成（尝试 $attempt 次），请检查网络、代理、仓库和权限。"
}
