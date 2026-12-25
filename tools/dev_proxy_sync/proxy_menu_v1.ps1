param([switch]$Task, [string]$SwitchUserSid)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)

$script:ProxyState = $null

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
    $child = Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -ArgumentList $arguments -Verb RunAs -PassThru
    try {
        Write-Host '请在弹出的「统一代理 7897」窗口中选择代理...' -ForegroundColor Yellow
        if (-not $child.WaitForExit(120000)) {
            try { $child.Kill() } catch { }
            throw '提权切换超时（120 秒）：未找到或未完成「统一代理 7897」窗口操作，已结束该进程。请重新运行并留意弹出的窗口。'
        }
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

. (Join-Path $PSScriptRoot 'proxy_state_v1.ps1')
$script:ProxyState = Show-ProxyState
Write-Host '统一代理 7897' -ForegroundColor Cyan
Write-Host '1  初始化（首次必做）    2  统一VPN本地端口7897    3  检查 7897'
Write-Host '4  配置开发环境    5  验证两仓库访问'
Write-Host '6  互斥图标管理（安装/恢复）    0  退出'
Write-Host '首次配置按 1 → 2 → 3 → 4 → 5 依次操作；已初始化可直接从 2 开始。初始化前先在客户端导入节点并退出界面/内核。'
$choice = [string](Read-Host '请选择')
if (-not $script:ProxyState.Ready -and $choice.Trim() -in @('2','3','4','5')) {
    Write-Host '配置尚未统一到 7897，请先选 1 初始化；当前未执行操作。' -ForegroundColor Yellow
    if ($Task) { [void](Read-Host '按回车关闭') }
    exit 1
}
$global:LASTEXITCODE = 0
try {
    switch ($choice.Trim()) {
        '1' {
            & (Join-Path $PSScriptRoot 'launch_initialize_v2.ps1')
            if ($LASTEXITCODE -eq 0) {
                Write-Host '配置已写入，代理尚未启动。请按 2 统一VPN本地端口7897或启动内核，再按 3 检查端口、按 5 验证仓库。桌面互斥图标可在完成后选 6 安装。'
            }
        }
        '2' { Invoke-ProxySwitch }
        '3' { & (Join-Path $PSScriptRoot 'guard_proxy_v1.ps1') -Status }
        '4' { & (Join-Path $PSScriptRoot 'run_proxy_sync_v2.ps1') -Mode Interactive }
        '5' { & (Join-Path $PSScriptRoot '..\git_sync.ps1') -AccessOnly -NoPause }
        '6' {
            Write-Host '互斥图标管理' -ForegroundColor Cyan
            Write-Host '1  安装或修复互斥图标    2  恢复直启图标    0  取消'
            $sub = [string](Read-Host '请选择')
            switch ($sub.Trim()) {
                '1' { & (Join-Path $PSScriptRoot 'proxy_shortcuts_v1.ps1') }
                '2' { & (Join-Path $PSScriptRoot 'proxy_shortcuts_v1.ps1') -Restore }
                '' { }
                '0' { }
                default { Write-Host '编号无效，未执行操作。' -ForegroundColor Red }
            }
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
if ($code -or (-not $Task -and $choice.Trim() -in '1','2','3','4','5','6')) { [void](Read-Host '按回车关闭') }
exit $code
