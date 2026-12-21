param([switch]$Task, [string]$SwitchUserSid)
$ErrorActionPreference = 'Stop'

function Invoke-ProxySwitch {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if ($SwitchUserSid -and $identity.User.Value -ne $SwitchUserSid) {
        throw '请使用当前用户的管理员权限。'
    }
    if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        & (Join-Path $PSScriptRoot 'desktop_proxy_v4.ps1') -KeepEnvironment
        return
    }
    if ($SwitchUserSid) { throw '未获得管理员权限。' }
    $arguments = '-NoProfile -STA -ExecutionPolicy Bypass -File "' + $PSCommandPath + '" -SwitchUserSid ' + $identity.User.Value
    $child = Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -ArgumentList $arguments -Verb RunAs -WindowStyle Hidden -PassThru
    try {
        $child.WaitForExit()
        if ($child.ExitCode) {
            . (Join-Path $PSScriptRoot 'proxy_messages_v1.ps1')
            throw (Get-ProxyFailureMessage $child.ExitCode)
        }
    } finally { $child.Dispose() }
}

if ($SwitchUserSid) {
    Invoke-ProxySwitch
    exit $LASTEXITCODE
}

Write-Host '统一代理 7897' -ForegroundColor Cyan
Write-Host '1  切换代理    2  配置开发环境    3  初始化    0  退出'
$choice = Read-Host '请选择'
$global:LASTEXITCODE = 0
try {
    switch ($choice.Trim()) {
        '1' { Invoke-ProxySwitch }
        '2' { & (Join-Path $PSScriptRoot 'run_proxy_sync_v2.ps1') -Mode Interactive }
        '3' { & (Join-Path $PSScriptRoot 'launch_initialize_v2.ps1') }
        default { exit 0 }
    }
    $code = $LASTEXITCODE
} catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    $code = 1
}
if (-not $Task -and ($code -or $choice.Trim() -eq '2')) { [void](Read-Host '按回车关闭') }
exit $code
