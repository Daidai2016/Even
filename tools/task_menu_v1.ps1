# Toolbox v1.7.3. Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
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
$menu = $main
while ($true) {
    Write-Host 'Codex Design 工具箱' -ForegroundColor Cyan
    if ($menu -eq $main) {
        Write-Host '新电脑按 1 → 2 → 3 操作。代理已就绪或日常同步选 2，重开 Codex 后选 3 验收。' -ForegroundColor DarkCyan
    }
    foreach ($key in $menu.Keys) { Write-Host "$key  $($menu[$key][0])" }
    $choice = ([string](Read-Host '输入编号，回车返回或退出')).Trim()
    if (!$choice -or $choice -eq '0') {
        if ($menu -eq $main) { exit 0 }
        $menu = $main
        continue
    }
    if (!$menu.Contains($choice)) { Write-Host '编号无效，请重新输入。' -ForegroundColor Yellow; continue }
    if ($menu -eq $main -and $choice -eq '5') { $menu = $maintenance; continue }
    break
}
$code = 0
foreach ($file in ($menu[$choice] | Select-Object -Skip 1)) {
    if ($file -eq 'lib\mcp_menu.ps1') {
        & (Join-Path $PSScriptRoot $file)
        exit $LASTEXITCODE
    }
    $extra = @()
    if ($file -in @('environment_check_v2.5.1.ps1','validate_repository.ps1')) { $extra = @('-NoPause') }
    if ($file -like '*proxy_menu*') { $extra = @('-Task') }
    & (Join-Path $PSHOME 'powershell.exe') -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot $file) @extra
    if ($LASTEXITCODE) { $code = $LASTEXITCODE }
}
exit $code
