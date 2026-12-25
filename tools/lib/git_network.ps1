# Windows PowerShell 5.1. Only retry read operations. Never print raw Git diagnostics.
# Resolve before invoking Git. PowerShell's location and git -C can differ.
function Resolve-GitCloneDestination {
    param([Parameter(Mandatory)][string]$Destination, [Parameter(Mandatory)][string]$ProjectPath)
    if ([string]::IsNullOrWhiteSpace($Destination) -or $Destination -match '^[A-Za-z]:(?![\\/])|^[\\/](?![\\/])|[\r\n]') {
        throw '克隆路径不明确，请使用完整绝对路径或相对仓库根目录的路径。'
    }
    $path = [IO.Path]::Combine($ProjectPath, $Destination)
    # PowerShell 5.1 can pass a quoted trailing backslash as a literal quote to git.exe.
    $full = [IO.Path]::GetFullPath($path)
    if ($full.Length -gt [IO.Path]::GetPathRoot($full).Length) { return $full.TrimEnd('\','/') }
    return $full
}

# Advisory only: Git for Windows can exhaust byte-based buffers before MAX_PATH.
function Test-GitClonePath {
    param([Parameter(Mandatory)][string]$Destination, [string]$ProjectPath = (Get-Location).Path)
    $full = (Resolve-GitCloneDestination -Destination $Destination -ProjectPath $ProjectPath).TrimEnd('\','/')
    $bytes = [Text.Encoding]::UTF8.GetByteCount($full)
    if ($bytes -ge 210) {
        Write-Warning "克隆目标为 $bytes 个 UTF-8 字节，Git 可能无法写入对象。建议使用短路径，例如 D:\Even 或 D:\codex-mcp。"
        return $false
    }
    return $true
}

function Test-TransientGitError {
    param([string]$Message)
    if ($Message -match 'filename too long|git_dir.{0,2} too big|certificate|cert_|untrusted|revocation|authentication|permission denied|access denied|not found|could not read username|(?:error: |HTTP/\S+ |HTTP |connect tunnel failed, response )(401|403|404|407)\b') { return $false }
    return $Message -match 'curl 18\b|failed to receive handshake|connection (?:was )?(reset|aborted|timed out)|operation timed out|(?:curl 28 )?operation too slow\b|schannel: server closed abruptly \(missing close_notify\)|connect tunnel failed, response (502|503|504)\b|timeout was reached|could not resolve (host|proxy)|failed to connect|early EOF|unexpected disconnect|empty reply from server|HTTP/2 stream .*not closed cleanly|(?:error: |HTTP/\S+ |HTTP )(408|429|500|502|503|504)\b'
}

function Invoke-GitRead {
    param(
        [string]$ProjectPath,
        [ValidateSet('ls-remote','fetch','clone')][string]$Action,
        [string[]]$GitArgs,
        [string]$RemoteUrl,
        [switch]$Quiet
    )
    if ($Action -eq 'clone') {
        $ProjectPath = (Resolve-Path -LiteralPath $ProjectPath -ErrorAction Stop).ProviderPath
        $cloneTarget = Resolve-GitCloneDestination -Destination $GitArgs[-1] -ProjectPath $ProjectPath
        $GitArgs = $GitArgs.Clone()
        $GitArgs[-1] = $cloneTarget
        $null = Test-GitClonePath -Destination $cloneTarget -ProjectPath $ProjectPath
    }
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
        # A different process may create the checkout while we wait.
        if ($Action -eq 'clone' -and $attempt -gt 1 -and (Test-Path -LiteralPath $cloneTarget -ErrorAction Stop)) {
            throw '克隆目标已存在，保留现场，不重试。'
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
        $diagnostic = $lines -join ' '
        if ($diagnostic -match 'git_dir.{0,2} too big|filename too long') {
            throw 'Git 路径过长。请保留原目录，改用较短的目标路径（如 D:\Even 或 D:\codex-mcp），克隆时指定 --config core.longpaths=true。'
        }
        if ($attempt -eq 3 -or !(Test-TransientGitError -Message $diagnostic)) { break }
        if ($Action -eq 'clone' -and (Test-Path -LiteralPath $cloneTarget -ErrorAction Stop)) {
            throw '克隆目标已存在，保留现场，不重试。'
        }
        if (!$Quiet) { Write-Host "Git 网络暂时中断，$attempt 秒后重试（第 $($attempt+1)/3 次）。" -ForegroundColor Yellow }
        Start-Sleep -Seconds $attempt
    }
    throw "Git $Action 未完成（尝试 $attempt 次），请检查网络、代理、仓库和权限。"
}
