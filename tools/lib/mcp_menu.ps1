# Windows PowerShell 5.1
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'mcp_repository.ps1')
$commands = @('Test','Install','Discover','Tools','Sync','Auto','Backup')
Write-Host "MCP 服务管理 · codex-mcp" -ForegroundColor Cyan
Write-Host "1  连通性检测       2  安装与修复       3  软件及端口发现"
Write-Host "4  查看工具清单     5  立即同步 GitHub  6  自动同步管理"
Write-Host "7  本地配置备份与恢复"
$id = ([string]::Concat((Read-Host '输入编号，回车取消'))).Trim()
if (!$id -or $id -eq '0') { exit 0 }
if ($id -notmatch '^[1-7]$') { exit 2 }
$action = $commands[[int]$id-1]
$repo = Resolve-McpRepository -Bootstrap:($action -eq 'Install')
if (!$repo) { throw '请先运行 7 → 2 安装 codex-mcp。' }
& (Join-Path $repo 'scripts\manage.ps1') $action
exit $LASTEXITCODE
