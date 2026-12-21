# Toolbox v1.1. Windows PowerShell 5.1. Only dispatch explicit choices to local scripts.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$actions = [ordered]@{
    '1'  = @('环境与 MCP 检查', 'environment_check_v2.5.1.ps1')
    '2'  = @('仓库验证', 'validate_repository.ps1')
    '3'  = @('统一代理 7897', 'dev_proxy_sync\proxy_menu_v1.ps1')
    '4'  = @('Git 状态', 'git_status.ps1')
    '5'  = @('同步 GitHub', 'git_sync.ps1')
    '6'  = @('提交并推送', 'git_publish_v2.1.2.ps1')
    '7'  = @('首次部署', 'setup_codex_design_workstation.ps1')
    '8'  = @('恢复工作区', 'bootstrap_workspace.ps1')
    '9'  = @('创建桌面工作台', 'create_desktop_shortcuts.ps1')
    '10' = @('配置仓库 Git 规范', 'configure_repository_git.ps1')
    '11' = @('安装工作流插件', 'install_codex_design_plugin.ps1')
    '12' = @('加固 Codex 全局配置', 'harden_codex_global_config.ps1')
}
Write-Host 'Codex Design 工具箱' -ForegroundColor Cyan
foreach ($group in @('1 2 3','4 5 6','7 8 9','10 11 12')) {
    $items = foreach ($key in $group.Split(' ')) { "$key  $($actions[$key][0])" }
    Write-Host ($items -join '     ·     ')
}
$choice = ([string](Read-Host '输入编号，回车退出')).Trim()
if (!$choice -or $choice -eq '0') { exit 0 }
if (!$actions.Contains($choice)) { Write-Host '编号无效，未执行操作。'; exit 1 }
$scriptPath = Join-Path $PSScriptRoot $actions[$choice][1]
if ($choice -eq '3') { & $scriptPath -Task; exit $LASTEXITCODE }
$extra = switch ($choice) {
    '1' { '-NoPause' }
    '2' { '-NoPause' }

}
$arguments = @('-NoProfile','-ExecutionPolicy','Bypass','-File',$scriptPath)
if ($extra) { $arguments += $extra }
& (Join-Path $PSHOME 'powershell.exe') @arguments
exit $LASTEXITCODE
