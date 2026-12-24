# Windows PowerShell 5.1. Only use an explicit local checkout or a sibling.
function Get-McpOrigin { return 'https://github.com/Daidai2016/codex-mcp.git' }

function Resolve-McpRepository {
    param([switch]$Bootstrap)
    $even = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
    . (Join-Path $PSScriptRoot 'git_network.ps1')
    $encoding = [Console]::OutputEncoding
    try {
        [Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
        $root = [string](& git -C $even config --local --get codex.mcpRoot 2>$null)
        if ($LASTEXITCODE -notin 0,1) { throw '无法读取 codex.mcpRoot，已停止。' }
    } finally { [Console]::OutputEncoding = $encoding }
    if (!$root) { $root = Join-Path (Split-Path $even -Parent) 'codex-mcp' }
    $root = Resolve-GitCloneDestination -Destination $root -ProjectPath $even
    $remote = Get-McpOrigin
    if (!(Test-Path -LiteralPath $root)) {
        if (!$Bootstrap) {
            $null = Test-GitClonePath -Destination $root -ProjectPath $even
            return
        }
        . (Join-Path $PSScriptRoot 'github_proxy_guard.ps1')
        if (!(Assert-GitHubProxy -ProjectPath $even).Success) { throw '代理检查失败。' }
        Invoke-GitRead -ProjectPath $even -RemoteUrl $remote -Action clone -GitArgs @('--config','core.longpaths=true','--branch','main','--single-branch','--',$remote,$root)
    }
    if (!(Test-Path -LiteralPath (Join-Path $root '.git')) -or
        ([string](& git -C $root remote get-url origin 2>$null)).Trim() -notin @($remote,($remote -replace '\.git$',''))) {
        throw 'codex-mcp 路径或仓库来源不匹配，已停止。'
    }
    foreach ($file in 'manage.ps1','local_mcp.py','desktop_mcp.py','test_mcp.py') {
        if (!(Test-Path -LiteralPath (Join-Path $root "scripts\$file") -PathType Leaf)) {
            throw 'codex-mcp 版本不完整，请先检查仓库。'
        }
    }
    return (Resolve-Path -LiteralPath $root).Path
}
