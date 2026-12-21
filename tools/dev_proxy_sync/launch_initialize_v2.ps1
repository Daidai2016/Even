# Double-click bootstrap v2.0. Elevates this user's initializer, never a proxy.
param(
    [switch]$Elevated,
    [switch]$RunInitializer,
    [string]$ExpectedUserSid,
    [string]$CodexDirectory = $(if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' })
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms

function Show-InitMessage {
    param([string]$Message,[switch]$Failed)
    $icon = if ($Failed) { [Windows.Forms.MessageBoxIcon]::Warning } else { [Windows.Forms.MessageBoxIcon]::Information }
    [Windows.Forms.MessageBox]::Show($Message,'一键初始化代理 7897',[Windows.Forms.MessageBoxButtons]::OK,$icon) | Out-Null
}

try {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    $sid = $identity.User.Value
    if ($ExpectedUserSid -and $sid -cne $ExpectedUserSid) {
        Show-InitMessage '管理员授权使用了另一个 Windows 账户，已停止。请使用当前用户的管理员权限初始化，避免改到其他人的配置。未执行初始化。' -Failed
        exit 1
    }
    $initializer = Join-Path $PSScriptRoot 'initialize_proxy_v2.ps1'
    if (-not (Test-Path -LiteralPath $initializer -PathType Leaf)) {
        Show-InitMessage '缺少初始化脚本。请完整拉取仓库，保留目录结构后重试。' -Failed
        exit 1
    }
    $codex = [IO.Path]::GetFullPath($CodexDirectory)
    if ($codex.Contains('"') -or $codex.Contains("`r") -or $codex.Contains("`n")) { throw 'Invalid configuration path.' }
    $powershell = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $isAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if ($RunInitializer) {
        if (-not $isAdmin) { exit 1 }
        [Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
        $global:LASTEXITCODE = 0
        & $initializer -CodexDirectory $codex
        exit $LASTEXITCODE
    }
    if (-not $isAdmin) {
        if ($Elevated) {
            Show-InitMessage '尚未获得管理员权限，未执行初始化。请在 Windows 授权提示中允许使用当前用户的管理员权限。' -Failed
            exit 1
        }
        Write-Host '正在请求 Windows 管理员权限，请在授权提示中选择允许。'
        $arguments = '-NoProfile -STA -ExecutionPolicy Bypass -File "' + $PSCommandPath + '" -Elevated -ExpectedUserSid "' + $sid + '" -CodexDirectory "' + $codex + '"'
        try {
            $elevatedProcess = Start-Process -FilePath $powershell -ArgumentList $arguments -Verb RunAs -WindowStyle Hidden -Wait -PassThru
            $elevatedProcess.Refresh()
            $code = $elevatedProcess.ExitCode
            $elevatedProcess.Dispose()
            if ($null -eq $code) { throw 'Cannot determine initialization result.' }
            exit $code
        } catch {
            if ($_.Exception.NativeErrorCode -eq 1223 -or $_.Exception.InnerException.NativeErrorCode -eq 1223) {
                Show-InitMessage '已取消管理员授权，未执行初始化，也未修改任何代理配置。' -Failed
            } else {
                Show-InitMessage '无法启动管理员初始化进程。请确认使用当前用户，并检查 Windows 授权提示是否被取消。' -Failed
            }
            exit 1
        }
    }

    # Launch only the initializer. It refuses running proxies and does not send network requests.
    $start = New-Object Diagnostics.ProcessStartInfo
    $start.FileName = $powershell
    $start.Arguments = '-NoProfile -STA -ExecutionPolicy Bypass -File "' + $PSCommandPath + '" -RunInitializer -ExpectedUserSid "' + $sid + '" -CodexDirectory "' + $codex + '"'
    $start.WorkingDirectory = $PSScriptRoot
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    $start.StandardOutputEncoding = New-Object Text.UTF8Encoding($false)
    $process = New-Object Diagnostics.Process
    $process.StartInfo = $start
    try {
        $process.Start() | Out-Null
        $outputTask = $process.StandardOutput.ReadToEndAsync()
        $errorTask = $process.StandardError.ReadToEndAsync()
        $process.WaitForExit()
        $output = $outputTask.GetAwaiter().GetResult()
        $errorTask.GetAwaiter().GetResult() | Out-Null
        $exitCode = $process.ExitCode
    } finally { $process.Dispose() }
    if ($exitCode -eq 0) {
        Show-InitMessage '初始化完成，已创建桌面“统一代理 7897”。已有配置先备份；未启动或切换代理，未改系统代理。如 Codex 环境已更新，请保存工作并重启 Codex。'
    } else {
        # The initializer intentionally emits fixed diagnostics, not raw config/parser errors.
        # Keep display limited to those known lines rather than exposing arbitrary child stderr.
        $diagnostic = @($output -split '\r?\n' | Where-Object {
            $_ -match '^初始化未完成，阶段：' -or
            $_ -match '^(代理界面或内核仍在运行|未识别到四款软件中的任何一款|已安装软件缺少本机配置|7897 被其他程序占用|本次配置写入已回滚|部分文件存在并发修改|请检查软件是否完成首次配置)' -or
            $_ -match '^(v2rayN|FlClash|Clash Verge|Clash Party) (找到多个安装副本|指定安装目录无效|本机配置结构不受支持|配置结构不受支持|对应内核未安装完整|内核未安装完整|TUN 已开启|有多个入站使用|内核配置须包含)'
        })
        $message = '初始化未完成。请先确保各软件及其内核均未运行、已完成首次配置及节点导入。'
        if ($diagnostic.Count) { $message += "`r`n`r`n" + ($diagnostic -join "`r`n") }
        Show-InitMessage $message -Failed
    }
    exit $exitCode
} catch {
    Show-InitMessage '初始化入口未能完成。请确认仓库文件完整、Codex 配置目录有效，并检查当前用户权限。入口不会自动启动或切换代理。' -Failed
    exit 1
}
