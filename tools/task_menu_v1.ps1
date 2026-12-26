# Toolbox v2.0.1. Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
. (Join-Path $PSScriptRoot 'lib\menu_nav.ps1')
$main = [ordered]@{
    '1' = @('统一代理 7897','dev_proxy_sync\proxy_menu_v1.ps1')
    '2' = @('一键部署与同步','sync_codex_workstation.ps1')
    '3' = @('环境、MCP 与仓库检查','validate_repository.ps1','environment_check_v2.5.1.ps1')
    '4' = @('MCP 服务管理','lib\mcp_menu.ps1')
    '5' = @('部署与维护')
    '6' = @('Skill 中文速查表','lib\skill_reference.ps1')
    '7' = @('提交并推送','git_publish_v2.2.2.ps1')
}
$maintenance = [ordered]@{
    '1' = @('重新部署本机','setup_codex_design_workstation.ps1')
    '2' = @('恢复工作区','bootstrap_workspace.ps1')
    '3' = @('创建桌面工作台','create_desktop_shortcuts.ps1')
    '4' = @('Git 状态','git_status.ps1')
    '5' = @('配置仓库 Git 规范','configure_repository_git.ps1')
    '6' = @('安装工作流插件','install_codex_design_plugin.ps1')
    '7' = @('加固 Codex 全局配置','harden_codex_global_config.ps1')
    '8' = @('仅验证仓库','validate_repository.ps1')
}
$noPause = @{
    'sync_codex_workstation.ps1' = $true
    'environment_check_v2.5.1.ps1' = $true
    'validate_repository.ps1' = $true
    'setup_codex_design_workstation.ps1' = $true
    'bootstrap_workspace.ps1' = $true
    'create_desktop_shortcuts.ps1' = $true
    'git_status.ps1' = $true
    'configure_repository_git.ps1' = $true
    'install_codex_design_plugin.ps1' = $true
}

function Invoke-TaskScript {
    param([string]$RelativePath, [string[]]$Arguments = @())
    return Invoke-ToolboxPowerShellFile -ScriptPath (Join-Path $PSScriptRoot $RelativePath) -Arguments $Arguments
}

function Invoke-SubMenu {
    param([string]$RelativePath, [hashtable]$Arguments = @{})
    return [int](& (Join-Path $PSScriptRoot $RelativePath) @Arguments)
}

$menu = $main
try {
while ($true) {
    if ($menu -eq $main) {
        Write-Host 'Codex Design 工具箱' -ForegroundColor Cyan
        Write-Host '新电脑按 1 → 2 → 3 操作。代理已就绪或日常同步选 2，重开 Codex 后选 3 验收。' -ForegroundColor DarkCyan
        foreach ($key in $main.Keys) { Write-Host "$key  $($main[$key][0])" }
        Write-Host '0  关闭终端窗口'
        $choice = Read-ToolboxChoice '输入编号，回车关闭'
        if ($null -eq $choice -or $choice -eq '' -or $choice -eq '0') { exit 0 }
        if (!$main.Contains($choice)) { Write-Host '编号无效，请重新输入。' -ForegroundColor Yellow; continue }
        if ($choice -eq '5') { $menu = $maintenance; continue }
    } else {
        Write-Host 'Codex Design 工具箱 · 部署与维护' -ForegroundColor Cyan
        foreach ($key in $maintenance.Keys) { Write-Host "$key  $($maintenance[$key][0])" }
        Write-Host '9  返回上级'
        Write-Host '0  关闭终端窗口'
        $choice = Read-ToolboxChoice '输入编号，回车返回上级'
        if ($null -eq $choice -or $choice -eq '') { $menu = $main; continue }
        if ($choice -eq '0') { exit 0 }
        if ($choice -eq '9') { $menu = $main; continue }
        if (!$maintenance.Contains($choice)) { Write-Host '编号无效，请重新输入。' -ForegroundColor Yellow; continue }
    }
    $entry = $menu[$choice]
    if ($entry[1] -eq 'lib\skill_reference.ps1') {
        # The local Skill server lives beyond the menu. Do not wait on its process tree.
        $code = 0
        try { & (Join-Path $PSScriptRoot $entry[1]) }
        catch {
            Write-Host '速查表启动失败，请检查 Python 和页面文件。' -ForegroundColor Red
            $code = 1
        }
        if (Show-ToolboxAfterTask $code) { continue }
        exit $code
    }
    if ($entry[1] -eq 'dev_proxy_sync\proxy_menu_v1.ps1') {
        $code = Invoke-SubMenu $entry[1] @{ Task = $true; FromMenu = $true; InProcess = $true }
        if ($code -eq $ToolboxParentCode) { $menu = $main; continue }
        exit $code
    }
    if ($entry[1] -eq 'lib\mcp_menu.ps1') {
        $code = Invoke-SubMenu $entry[1] @{ FromMenu = $true; InProcess = $true }
        if ($code -eq $ToolboxParentCode) { $menu = $main; continue }
        exit $code
    }
    $code = 0
    foreach ($file in ($entry | Select-Object -Skip 1)) {
        $extra = @()
        if ($noPause.ContainsKey($file)) { $extra = @('-NoPause') }
        $step = Invoke-TaskScript $file $extra
        if ($step) { $code = $step }
    }
    if (Show-ToolboxAfterTask $code) { continue }
    exit $code
}
} finally {
    Clear-ToolboxPythonCache
}
