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
Write-Host '1  切换代理    2  配置开发环境    3  初始化'
Write-Host '4  安装或修复互斥图标    5  恢复直启图标    6  检查 7897'
Write-Host '7  验证两仓库访问    0  退出'
Write-Host '首次配置选 3，启动代理后选 6 检查端口，按需选 2 配置开发环境，最后选 7 验证。'
$choice = [string](Read-Host '请选择')
$global:LASTEXITCODE = 0
try {
    switch ($choice.Trim()) {
        '1' { Invoke-ProxySwitch }
        '2' { & (Join-Path $PSScriptRoot 'run_proxy_sync_v2.ps1') -Mode Interactive }
        '3' {
            & (Join-Path $PSScriptRoot 'launch_initialize_v2.ps1')
            if ($LASTEXITCODE -eq 0) {
                Write-Host '配置已写入，代理尚未启动。请启动代理后重新进入此菜单选 7 验证。以下是独立的桌面互斥设置，取消或失败不影响已完成的初始化。'
                & (Join-Path $PSScriptRoot 'proxy_shortcuts_v1.ps1')
            }
        }
        '4' { & (Join-Path $PSScriptRoot 'proxy_shortcuts_v1.ps1') }
        '5' { & (Join-Path $PSScriptRoot 'proxy_shortcuts_v1.ps1') -Restore }
        '6' { & (Join-Path $PSScriptRoot 'guard_proxy_v1.ps1') -Status }
        '7' {
            & (Join-Path $PSScriptRoot '..\git_sync.ps1') -AccessOnly -NoPause
        }
        '' { exit 0 }
        '0' { exit 0 }
        default { throw '编号无效，未执行操作。' }
    }
    $code = $LASTEXITCODE
} catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    $code = 1
}
if (-not $Task -and ($code -or $choice.Trim() -in '2','3','4','5','6','7')) { [void](Read-Host '按回车关闭') }
exit $code
