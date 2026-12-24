# Windows PowerShell 5.1. Scope PATH changes to the deployment and its child processes.
function Test-BaseCommand([string]$Program, [string[]]$Arguments) {
    $ErrorActionPreference='Continue'
    & $Program @Arguments *> $null
    return ($LASTEXITCODE -eq 0)
}

function Test-BasePackage([string]$Id) {
    switch ($Id) {
        'Git.Git' { return [bool](Get-Command git.exe -ErrorAction SilentlyContinue) }
        'GitHub.GitLFS' {
            if (!(Get-Command git.exe -ErrorAction SilentlyContinue)) { return $false }
            return (Test-BaseCommand 'git.exe' @('lfs','version'))
        }
        'Python.Python.3.13' {
            $paths = @(Get-Command python.exe -All -ErrorAction SilentlyContinue | ForEach-Object Source)
            $paths += @("$env:LOCALAPPDATA\Programs\Python\Python313\python.exe","$env:ProgramFiles\Python313\python.exe")
            foreach ($exe in $paths) {
                if ($exe -like '*\Microsoft\WindowsApps\python.exe' -or !(Test-Path -LiteralPath $exe)) { continue }
                if (Test-BaseCommand $exe @('-I','-B','-c','import tomllib,venv; import sys; sys.exit(sys.version_info < (3,11))')) {
                    $env:Path = (Split-Path $exe -Parent) + ';' + $env:Path
                    return $true
                }
            }
            return $false
        }
        'OpenJS.NodeJS.LTS' {
            if (!(Get-Command node.exe -ErrorAction SilentlyContinue)) { return $false }
            & node.exe -e "process.exit(Number(process.versions.node.split('.')[0]) >= 22 ? 0 : 1)"
            return (!$LASTEXITCODE -and (Get-Command npm.cmd -ErrorAction SilentlyContinue) -and (Get-Command npx.cmd -ErrorAction SilentlyContinue))
        }
        'Microsoft.VisualStudioCode' { return [bool](Get-Command code.cmd -ErrorAction SilentlyContinue) }
        'OpenAI.Codex' { return [bool](Get-Command codex.cmd,codex.exe -ErrorAction SilentlyContinue) }
        default { throw '未知软件包。' }
    }
}

function Install-BasePackage([string]$Id,[string]$Root) {
    if (!(Get-Command winget.exe -ErrorAction SilentlyContinue)) { throw "请安装 Windows 应用安装程序 (WinGet)，再补装 $Id。" }
    . (Join-Path $PSScriptRoot 'github_proxy_guard.ps1')
    if (!(Assert-GitHubProxy -ProjectPath $Root).Success) { throw '代理校验失败。' }
    if (([uri]$env:HTTPS_PROXY).UserInfo) { throw '请手动安装依赖，避免把代理凭据传给 WinGet。' }
    Write-Host "正在补装 $Id，请留意 Windows 授权提示。"
    & winget.exe install --id $Id --exact --source winget --silent --no-upgrade --proxy $env:HTTPS_PROXY
    if ($LASTEXITCODE) { throw "$Id 安装未完成，请核对 WinGet 提示、版本及权限后重试。" }
    $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User') + ';' + $env:Path
}

function Initialize-WorkstationBase([string]$Root) {
    if (!(Test-Path -LiteralPath (Join-Path $Root '.git'))) { throw '请使用 Git 完整克隆 Even，不能使用 ZIP 解压目录。' }
    if (!(Get-Command git.exe -ErrorAction SilentlyContinue)) { throw '请先安装 Git 并完整克隆 Even。' }
    Write-Host '安装前检查克隆、代理和两个私有仓库的读取权限。' -ForegroundColor Cyan
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'tools\git_sync.ps1') -CheckOnly -WithMcp -NoPause
    if ($LASTEXITCODE) { throw '仓库预检失败，未安装软件。请核对上方提示，代理验证可用工具箱 1 → 5。' }
    Write-Host '步骤 1 · 检查基础软件，只补装缺少的程序。' -ForegroundColor Cyan
    foreach ($id in 'Git.Git','GitHub.GitLFS','OpenJS.NodeJS.LTS','Microsoft.VisualStudioCode','OpenAI.Codex','Python.Python.3.13') {
        if (!(Test-BasePackage $id)) {
            Install-BasePackage $id $Root
            if (!(Test-BasePackage $id)) { throw "$id 版本或 PATH 未就绪。请重开终端后运行菜单 2。" }
        }
        Write-Host "  已就绪  $id"
    }
    if (!(Test-BaseCommand 'python.exe' @('-I','-m','pip','--version'))) {
        & python.exe -I -m ensurepip
        if ($LASTEXITCODE) { throw 'Python 缺少 pip，请修复 Python 安装。' }
    }
    Write-Host '步骤 2 · 检查 GitHub、工作站与 MCP 仓库。首次使用请先登录 Codex 桌面版并开启需要的桌面服务。' -ForegroundColor Cyan
}

function Update-McpCheckout([string]$Root) {
    . (Join-Path $PSScriptRoot 'github_proxy_guard.ps1')
    if (!(Assert-GitHubProxy -ProjectPath $Root).Success) { throw 'MCP 仓库代理检查失败。' }
    $origin = & git.exe -C $Root -c core.longpaths=true remote get-url origin
    if ($LASTEXITCODE -or $origin -notmatch '^https://github\.com/Daidai2016/codex-mcp(?:\.git)?$') { throw 'MCP 远程来源不匹配。' }
    & git.exe -C $Root -c core.longpaths=true config --local core.longpaths true
    if ($LASTEXITCODE) { throw '无法配置 MCP 仓库长路径支持。' }
    function Confirm-CleanMcpMain {
        $branch = & git.exe -C $Root -c core.longpaths=true branch --show-current
        if ($LASTEXITCODE -or $branch -ne 'main') { throw 'MCP 仓库不在 main，已停止。' }
        $changes = @(& git.exe -C $Root -c core.longpaths=true status --porcelain)
        if ($LASTEXITCODE -or $changes.Count) { throw 'MCP 仓库有本地修改或状态异常，保留现场。' }
    }
    Confirm-CleanMcpMain
    . (Join-Path $PSScriptRoot 'git_network.ps1')
    Invoke-GitRead -ProjectPath $Root -Action fetch -GitArgs @('--no-tags','origin','refs/heads/main:refs/remotes/origin/main')
    $target = & git.exe -C $Root -c core.longpaths=true rev-parse --verify refs/remotes/origin/main
    if ($LASTEXITCODE -or !$target) { throw '无法解析 MCP 远程版本。' }
    Confirm-CleanMcpMain
    & git.exe -C $Root -c core.longpaths=true merge-base --is-ancestor HEAD $target
    if ($LASTEXITCODE) { throw 'MCP 本地领先或发生分叉，停止部署，不重置本地提交。' }
    & git.exe -C $Root -c core.longpaths=true merge --ff-only --no-overwrite-ignore $target | Out-Host
    if ($LASTEXITCODE) { throw 'MCP 仅快进更新失败。' }
    Confirm-CleanMcpMain
    if ((& git.exe -C $Root -c core.longpaths=true rev-parse HEAD) -ne $target) { throw 'MCP 更新后版本不一致。' }
}

function Start-McpMigration([string]$Root) {
    . (Join-Path $PSScriptRoot 'mcp_repository.ps1')
    $repo = Resolve-McpRepository -Bootstrap
    Update-McpCheckout $repo
    $entry = Join-Path $repo 'scripts\migration.ps1'
    if (!(Test-Path -LiteralPath $entry -PathType Leaf)) { throw 'codex-mcp 缺少换机入口。' }
    # codex-mcp 的 Prepare 以 UTF-8 输出，父进程走管道时须按 UTF-8 解码，否则中文乱码。
    $previousOutputEncoding = [Console]::OutputEncoding
    try {
        [Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $entry Prepare | Out-Host
    } finally { [Console]::OutputEncoding = $previousOutputEncoding }
    if ($LASTEXITCODE) { throw '换机预检失败。' }
    return $repo
}
