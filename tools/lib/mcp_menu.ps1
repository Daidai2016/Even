# Windows PowerShell 5.1
param([switch]$FromMenu, [switch]$InProcess)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'mcp_repository.ps1')
. (Join-Path $PSScriptRoot 'menu_nav.ps1')
$commands = @('Test','Install','Discover','Tools','Sync','Auto','Backup')

function Invoke-McpMenu {
    while ($true) {
        Write-Host 'MCP 服务管理 · codex-mcp' -ForegroundColor Cyan
        Write-Host '1  连通性检测       2  安装与修复       3  软件及端口发现'
        Write-Host '4  查看工具清单     5  立即同步 GitHub  6  自动同步管理'
        Write-Host '7  本地配置备份与恢复'
        Write-Host '8  返回上级           0  关闭终端窗口'
        $id = Read-ToolboxChoice '输入编号，回车关闭'
        if ($null -eq $id -or $id -eq '' -or $id -eq '0') { return 0 }
        if ($id -eq '8') {
            if ($FromMenu) { return $ToolboxParentCode }
            return 0
        }
        if ($id -notmatch '^[1-7]$') {
            Write-Host '编号无效，未执行操作。' -ForegroundColor Yellow
            return 2
        }
        $action = $commands[[int]$id-1]
        $code = 0
        try {
            $repo = Resolve-McpRepository -Bootstrap:($action -eq 'Install')
            if (!$repo) { throw '请先运行 4 → 2 安装 codex-mcp。' }
            $code = Invoke-ToolboxPowerShellFile -ScriptPath (Join-Path $repo 'scripts\manage.ps1') -Arguments @($action)
        } catch {
            Write-Host $_.Exception.Message -ForegroundColor Red
            $code = 1
        }
        if (Show-ToolboxAfterTask $code) { continue }
        return $code
    }
}

$result = Invoke-McpMenu
Clear-ToolboxPythonCache
if ($InProcess) { return [int]$result }
exit [int]$result
