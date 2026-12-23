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
    if (Get-Command git.exe -ErrorAction SilentlyContinue) {
        if (!(Assert-GitHubProxy -ProjectPath $Root).Success) { throw '代理校验失败。' }
    } else {
        $value = Get-WindowsProxyValue
        if (!$value -or (Test-GitHubNoProxyBypass)) { throw '安装 Git 前请先配置可用的 Windows 代理。' }
        $ep = ConvertTo-ProxyEndpoint -ProxyValue $value
        if (!$ep -or !(Test-ProxyEndpointReachable -HostName $ep.Host -Port $ep.Port)) { throw 'Windows 代理不可用。' }
        $env:HTTPS_PROXY = $ep.Uri
    }
    if (([uri]$env:HTTPS_PROXY).UserInfo) { throw '请手动安装依赖，避免把代理凭据传给 WinGet。' }
    Write-Host "正在补装 $Id，请留意 Windows 授权提示。"
    & winget.exe install --id $Id --exact --source winget --silent --no-upgrade --proxy $env:HTTPS_PROXY
    if ($LASTEXITCODE) { throw "$Id 安装未完成，请核对 WinGet 提示、版本及权限后重试。" }
    $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User') + ';' + $env:Path
}

function Initialize-WorkstationBase([string]$Root) {
    Write-Host '步骤 1 · 检查基础软件，只补装缺少的程序。' -ForegroundColor Cyan
    foreach ($id in 'Git.Git','GitHub.GitLFS','OpenJS.NodeJS.LTS','Microsoft.VisualStudioCode','OpenAI.Codex','Python.Python.3.13') {
        if (!(Test-BasePackage $id)) {
            Install-BasePackage $id $Root
            if (!(Test-BasePackage $id)) { throw "$id 版本或 PATH 未就绪。请重开终端后运行菜单 3。" }
        }
        Write-Host "  已就绪  $id"
    }
    if (!(Test-BaseCommand 'python.exe' @('-I','-m','pip','--version'))) {
        & python.exe -I -m ensurepip
        if ($LASTEXITCODE) { throw 'Python 缺少 pip，请修复 Python 安装。' }
    }
    if (!(Test-Path -LiteralPath (Join-Path $Root '.git'))) { throw '请使用 Git 完整克隆 Even，不能使用 ZIP 解压目录。' }
    Write-Host '步骤 2 · 检查 GitHub、工作站与 MCP 仓库。首次使用请先登录 Codex 桌面版并开启需要的桌面服务。' -ForegroundColor Cyan
}

function Update-McpCheckout([string]$Root) {
    . (Join-Path $PSScriptRoot 'github_proxy_guard.ps1')
    if (!(Assert-GitHubProxy -ProjectPath $Root).Success) { throw 'MCP 仓库代理检查失败。' }
    $origin = & git.exe -C $Root remote get-url origin
    if ($LASTEXITCODE -or $origin -notmatch '^https://github\.com/Daidai2016/codex-mcp(?:\.git)?$') { throw 'MCP 远程来源不匹配。' }
    function Confirm-CleanMcpMain {
        $branch = & git.exe -C $Root branch --show-current
        if ($LASTEXITCODE -or $branch -ne 'main') { throw 'MCP 仓库不在 main，已停止。' }
        $changes = @(& git.exe -C $Root status --porcelain)
        if ($LASTEXITCODE -or $changes.Count) { throw 'MCP 仓库有本地修改或状态异常，保留现场。' }
    }
    Confirm-CleanMcpMain
    & git.exe -C $Root fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
    if ($LASTEXITCODE) { throw 'MCP 远程更新检查失败。' }
    $target = & git.exe -C $Root rev-parse --verify refs/remotes/origin/main
    if ($LASTEXITCODE -or !$target) { throw '无法解析 MCP 远程版本。' }
    Confirm-CleanMcpMain
    & git.exe -C $Root merge-base --is-ancestor HEAD $target
    if ($LASTEXITCODE) { throw 'MCP 本地领先或发生分叉，停止部署，不重置本地提交。' }
    & git.exe -C $Root merge --ff-only --no-overwrite-ignore $target | Out-Host
    if ($LASTEXITCODE) { throw 'MCP 仅快进更新失败。' }
    Confirm-CleanMcpMain
    if ((& git.exe -C $Root rev-parse HEAD) -ne $target) { throw 'MCP 更新后版本不一致。' }
}

function Start-McpMigration([string]$Root) {
    . (Join-Path $PSScriptRoot 'mcp_repository.ps1')
    $repo = Resolve-McpRepository -Bootstrap
    Update-McpCheckout $repo
    $entry = Join-Path $repo 'scripts\migration.ps1'
    if (!(Test-Path -LiteralPath $entry -PathType Leaf)) { throw 'codex-mcp 缺少换机入口。' }
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $entry Prepare | Out-Host
    if ($LASTEXITCODE) { throw '换机预检失败。' }
    return $repo
}
