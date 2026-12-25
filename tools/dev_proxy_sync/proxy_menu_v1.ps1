param([switch]$Task, [switch]$FromMenu, [switch]$InProcess, [string]$SwitchUserSid)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
. (Join-Path $PSScriptRoot '..\lib\menu_nav.ps1')

$script:ProxyState = $null

function Invoke-ProxySwitch {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if ($SwitchUserSid -and $identity.User.Value -ne $SwitchUserSid) {
        throw '请使用当前用户的管理员权限。'
    }
    if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        $code = Invoke-ToolboxPowerShellFile -ScriptPath (Join-Path $PSScriptRoot 'desktop_proxy_v4.ps1') -Arguments @('-KeepEnvironment') -Sta
        if ($code) {
            . (Join-Path $PSScriptRoot 'proxy_messages_v1.ps1')
            throw (Get-ProxyFailureMessage $code)
        }
        return 0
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
    return 0
}

if ($SwitchUserSid) {
    $elevatedCode = Invoke-ProxySwitch
    exit $elevatedCode
}

. (Join-Path $PSScriptRoot 'proxy_state_v1.ps1')

function Invoke-ProxyChild {
    param([string]$Script, [string[]]$Arguments = @())
    return Invoke-ToolboxPowerShellFile -ScriptPath (Join-Path $PSScriptRoot $Script) -Arguments $Arguments
}

function Invoke-ProxyMenu {
    $blocked = $false
    while ($true) {
        $script:ProxyState = Show-ProxyState
        Write-Host '统一代理 7897' -ForegroundColor Cyan
        Write-Host '1  初始化（首次必做）    2  统一VPN本地端口7897    3  检查 7897'
        Write-Host '4  配置开发环境    5  验证两仓库访问'
        Write-Host '6  互斥图标管理（安装/恢复）    7  返回上级    0  关闭终端窗口'
        Write-Host '首次配置按 1 → 2 → 3 → 4 → 5 依次操作；已初始化可直接从 2 开始。初始化前先在客户端导入节点并退出界面/内核。'
        $choice = Read-ToolboxChoice '请选择'
        if ($null -eq $choice) {
            if ($blocked) { return 1 }
            return 0
        }
        if ($choice -eq '' -or $choice -eq '0') { return 0 }
        if ($choice -eq '7') {
            if ($FromMenu) { return $ToolboxParentCode }
            return 0
        }
        if ($choice -notin @('1','2','3','4','5','6')) {
            Write-Host '编号无效，请重新输入。' -ForegroundColor Yellow
            continue
        }
        if (-not $script:ProxyState.Ready -and $choice -in @('2','3','4','5')) {
            Write-Host '配置尚未统一到 7897，请先选 1 初始化；当前未执行操作。' -ForegroundColor Yellow
            $blocked = $true
            continue
        }
        $blocked = $false

        if ($choice -eq '6') {
            $leaveSub = $false
            while (-not $leaveSub) {
                Write-Host ''
                Write-Host '互斥图标管理' -ForegroundColor Cyan
                Write-Host '1  安装或修复互斥图标    2  恢复直启图标'
                Write-Host '3  返回上级    0  关闭终端窗口'
                $sub = Read-ToolboxChoice '请选择'
                if ($null -eq $sub) { return 0 }
                if ($sub -eq '' -or $sub -eq '0') { return 0 }
                if ($sub -eq '3') { $leaveSub = $true; break }
                if ($sub -notin @('1','2')) {
                    Write-Host '编号无效，未执行操作。' -ForegroundColor Yellow
                    continue
                }
                $code = 0
                try {
                    if ($sub -eq '1') { $code = Invoke-ProxyChild 'proxy_shortcuts_v1.ps1' }
                    else { $code = Invoke-ProxyChild 'proxy_shortcuts_v1.ps1' @('-Restore') }
                } catch {
                    Write-Host $_.Exception.Message -ForegroundColor Red
                    $code = 1
                }
                if (Show-ToolboxAfterTask $code) { continue }
                return $code
            }
            continue
        }

        $code = 0
        try {
            switch ($choice) {
                '1' {
                    $code = Invoke-ProxyChild 'launch_initialize_v2.ps1'
                    if ($code -eq 0) {
                        Write-Host '配置已写入，代理尚未启动。请按 2 统一VPN本地端口7897或启动内核，再按 3 检查端口、按 5 验证仓库。桌面互斥图标可在完成后选 6 安装。'
                    }
                }
                '2' { $code = Invoke-ProxySwitch }
                '3' { $code = Invoke-ProxyChild 'guard_proxy_v1.ps1' @('-Status') }
                '4' { $code = Invoke-ProxyChild 'run_proxy_sync_v2.ps1' @('-Mode','Interactive') }
                '5' { $code = Invoke-ProxyChild '..\git_sync.ps1' @('-AccessOnly','-NoPause') }
            }
        } catch {
            Write-Host $_.Exception.Message -ForegroundColor Red
            $code = 1
        }
        if (Show-ToolboxAfterTask $code) { continue }
        return $code
    }
}

$result = Invoke-ProxyMenu
Clear-ToolboxPythonCache
if ($InProcess) { return [int]$result }
exit [int]$result
