# ==================================================
# Codex Skills and Plugins Reconciler V1.5.2
# Windows PowerShell 5.1 / UTF-8 with BOM
# ==================================================

param(
    [switch]$CheckOnly,
    [switch]$SkillsOnly,
    [switch]$SkipDesktopShortcuts,
    [switch]$NoPause
)

$ErrorActionPreference = "Stop"

. (Join-Path $PSScriptRoot "lib\codex_cli.ps1")
$ProjectPath = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$ManifestPath = Join-Path $ProjectPath "tools\config\codex_capabilities.json"
$ProxyGuardPath = Join-Path $ProjectPath "tools\lib\github_proxy_guard.ps1"
$PluginInstallerPath = Join-Path $ProjectPath "tools\install_codex_design_plugin.ps1"
$LocalizationPath = Join-Path $ProjectPath "tools\localize_codex_skills.ps1"


function Get-WindowsPowerShell {
    $Candidate = Join-Path `
        $env:SystemRoot `
        "System32\WindowsPowerShell\v1.0\powershell.exe"

    if (Test-Path -LiteralPath $Candidate -PathType Leaf) {
        return $Candidate
    }

    $Command = Get-Command "powershell.exe" -ErrorAction SilentlyContinue |
        Select-Object -First 1

    if ($null -eq $Command) {
        throw "未检测到 Windows PowerShell。"
    }

    return $Command.Source
}


function Invoke-ChildScript {
    param(
        [string]$ScriptPath,
        [string[]]$Arguments = @()
    )

    if (-not (Test-Path -LiteralPath $ScriptPath -PathType Leaf)) {
        throw "缺少同步组件：$ScriptPath"
    }

    $ChildArguments = @(
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        $ScriptPath
    ) + $Arguments

    & $script:PowerShellExe @ChildArguments

    if ($LASTEXITCODE -ne 0) {
        throw "同步组件执行失败：$(Split-Path -Leaf $ScriptPath)"
    }
}


function Invoke-Codex {
    param([string[]]$Arguments)

    if ($Arguments -contains 'list') {
        return Read-CodexListJson -CliPath $script:CodexExe -Folder $ProjectPath -Query $Arguments
    }

    $PreviousPreference = $ErrorActionPreference

    try {
        $ErrorActionPreference = "Continue"
        $Output = @(& $script:CodexExe @Arguments 2>$null)
        $ExitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $PreviousPreference
    }

    if ($ExitCode -ne 0) {
        throw "Codex 命令执行失败：$($Arguments -join ' ')"
    }

    return @($Output)
}


function Sync-GlobalSkills {
    param([string]$Mode)
    $entry = Join-Path $PSScriptRoot 'lib\global_skills.py'
    $env:CODEX_SKILL_PROXY_CHECKED = $null
    & python.exe -I -B $entry $Mode
    if ($LASTEXITCODE -eq 3 -and $Mode -eq 'apply') {
        . $ProxyGuardPath
        $guard = Test-GitHubProxyGuard -ProjectPath $ProjectPath
        if (!$guard.Success) { throw $guard.Message }
        try {
            $env:CODEX_SKILL_PROXY_CHECKED = '1'
            & python.exe -I -B $entry $Mode
        } finally {
            $env:CODEX_SKILL_PROXY_CHECKED = $null
        }
    }
    if ($LASTEXITCODE -ne 0) { throw '全局技能或调用策略未通过校验。' }
}


function Test-RemotePluginCache {
    param([string]$Name)
    if ($Name -cnotmatch '\A[a-z0-9][a-z0-9_-]*\z') { return $false }
    $base = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
    $folder = Join-Path $base "plugins\cache\openai-curated-remote\$Name"
    try {
        $record = Get-Content -LiteralPath (Join-Path $folder '.codex-remote-plugin-install.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        if ([string]::IsNullOrWhiteSpace($record.remote_plugin_id)) { return $false }
        foreach ($version in Get-ChildItem -LiteralPath $folder -Directory) {
            foreach ($file in '.codex-plugin\plugin.json','plugin.json') {
                $path = Join-Path $version.FullName $file
                if (!(Test-Path -LiteralPath $path -PathType Leaf)) { continue }
                $info = Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
                if ($info.name -ceq $Name -and $info.version -ceq $version.Name) { return $true }
            }
        }
    } catch { return $false }
    return $false
}


function Read-RemoteInstalledPlugins {
    # app-server refreshes .system skills on startup. Match the desktop build if installed.
    $cli = $script:CodexExe
    if (Get-Command Get-AppxPackage -ErrorAction SilentlyContinue) {
        $app = Get-AppxPackage -Name OpenAI.Codex -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($app.InstallLocation) {
            $binary = Join-Path $app.InstallLocation 'app\resources\codex.exe'
            if (Test-Path -LiteralPath $binary -PathType Leaf) { $cli = $binary }
        }
    }
    $result = & python.exe -I -B (Join-Path $PSScriptRoot 'lib\remote_plugins.py') $cli
    if ($LASTEXITCODE) { throw '无法读取远程账户的已安装插件列表。' }
    return $result
}


function Get-InstalledPluginIds {
    param([string]$Market, [string[]]$Required)
    $remote = $Market -eq 'openai-curated-remote'
    if ($remote) { Write-Host '正在查询账户已安装的插件，单次最多等待 30 秒。' }
    for ($attempt = 0; $attempt -lt 2; $attempt++) {
        try {
            $json = if ($remote) {
                Read-RemoteInstalledPlugins
            } else {
                Invoke-Codex -Arguments @('plugin','list','--marketplace',$Market,'--json')
            }
            $data = $json | ConvertFrom-Json
            if ($data.installed -isnot [array]) { throw '插件列表格式异常。' }
        } catch {
            if (!$remote) { throw }
            $missing = @($Required | Where-Object { !(Test-RemotePluginCache ($_ -split '@')[0]) })
            if ($missing.Count) { throw "远程插件查询失败，缺少有效本地安装记录：$($missing -join ', ')" }
            Write-Warning "远程市场查询失败或超时，已核对 $($Required.Count) 个插件的本地安装记录和清单。账户状态未在线核验，未更改远程插件。"
            return $Required
        }
        $ids = @($data.installed | ForEach-Object { $_.pluginId } | Where-Object { $_ -in $Required })
        if (!$remote) { return $ids }
        $unconfirmed = @($Required | Where-Object { $_ -notin $ids })
        if (!$unconfirmed.Count) {
            Write-Host "已在线核验账户中的 $($Required.Count) 个受管插件。"
            return $ids
        }
        if ($attempt) { return $ids }
        Write-Host '首次查询未找到部分远程插件，正在复查账户插件列表。'
    }
}


function Sync-Plugins {
    param([object]$Manifest)

    $CodexVersion = Get-CodexVersionResult

    if (-not $CodexVersion.Success) {
        throw "Codex：$($CodexVersion.Value)"
    }

    $script:CodexExe = $CodexVersion.Path

    foreach ($PluginName in @($Manifest.repositoryPlugins)) {
        $Arguments = @("-PluginName", [string]$PluginName, "-NoPause")

        if ($CheckOnly) {
            $Arguments += "-CheckOnly"
        }

        Invoke-ChildScript `
            -ScriptPath $PluginInstallerPath `
            -Arguments $Arguments
    }

    # Register upstream marketplaces only when a dependent plugin is missing.
    # Existing local marketplace registrations remain untouched.
    $InstalledIds = @(
        foreach ($group in ($Manifest.managedPlugins | Group-Object { ($_ -split '@')[1] })) {
            Get-InstalledPluginIds -Market $group.Name -Required $group.Group
        }
    )
    foreach ($Marketplace in @($Manifest.pluginMarketplaces)) {
        if ($null -eq $Marketplace) { continue }
        $MissingForMarketplace = @($Manifest.managedPlugins | Where-Object {
            ([string]$_).EndsWith("@" + [string]$Marketplace.name) -and
            $InstalledIds -notcontains [string]$_
        })
        if ($MissingForMarketplace.Count -eq 0 -or $CheckOnly) { continue }
        . $ProxyGuardPath
        $Guard = Test-GitHubProxyGuard -ProjectPath $ProjectPath
        if (-not $Guard.Success) { throw $Guard.Message }
        $MarketplaceData = (Invoke-Codex -Arguments @("plugin", "marketplace", "list", "--json") | Out-String) | ConvertFrom-Json
        if (@($MarketplaceData.marketplaces | Where-Object { $_.name -eq $Marketplace.name }).Count -eq 0) {
            $AddArguments = @("plugin", "marketplace", "add", [string]$Marketplace.source, "--json")
            foreach ($SparsePath in @($Marketplace.sparse)) {
                $AddArguments += @("--sparse", [string]$SparsePath)
            }
            [void](Invoke-Codex -Arguments $AddArguments)
        }
    }

    foreach ($PluginId in @($Manifest.managedPlugins)) {
        if ($InstalledIds -contains [string]$PluginId) {
            continue
        }

        if ($CheckOnly) {
            throw "缺少插件：$PluginId"
        }

        . $ProxyGuardPath
        $Guard = Test-GitHubProxyGuard -ProjectPath $ProjectPath
        if (-not $Guard.Success) { throw $Guard.Message }
        [void](Invoke-Codex -Arguments @(
            "plugin", "add", [string]$PluginId, "--json"
        ))
        Write-Host "  已安装插件：$PluginId" -ForegroundColor Green
    }
}


function Sync-SkillCommands {
    param([string]$Mode)

    Write-Host "核验 Skill 命令" -ForegroundColor Cyan
    if ($Mode -eq 'apply') {
        . $ProxyGuardPath
        $guard = Test-GitHubProxyGuard -ProjectPath $ProjectPath
        if (!$guard.Success) { throw $guard.Message }
    }
    & python.exe -I -B (Join-Path $PSScriptRoot 'lib\skill_commands.py') $Mode
    if ($LASTEXITCODE -ne 0) { throw 'Skill 命令未全部就绪，请检查命令版本、网络和 PATH。' }
}


try {
    $script:PowerShellExe = Get-WindowsPowerShell

    if (-not (Test-Path -LiteralPath $ManifestPath -PathType Leaf)) {
        throw "缺少能力清单：tools\config\codex_capabilities.json"
    }

    $Manifest = Get-Content `
        -LiteralPath $ManifestPath `
        -Raw `
        -Encoding UTF8 |
        ConvertFrom-Json

    if ([int]$Manifest.schemaVersion -ne 2) {
        throw "不支持的能力清单版本。"
    }

    Write-Host ""
    Write-Host "==============================================" -ForegroundColor Cyan
    Write-Host " Codex Skills 与插件同步" -ForegroundColor Cyan
    Write-Host "==============================================" -ForegroundColor Cyan
    Write-Host "模式：$(if ($CheckOnly) { '只读检查' } else { '补齐缺失能力' })"
    $Mode = if ($CheckOnly) { 'check' } else { 'apply' }
    & python.exe -I -B (Join-Path $PSScriptRoot 'lib\managed_skills.py') $Mode
    if ($LASTEXITCODE -ne 0) { throw '自研 Skill 存在差异或同步失败，未覆盖冲突文件。' }

    Sync-GlobalSkills -Mode $Mode
    $uiArgs = @('-GlobalSkillsOnly','-NoPause')
    if ($CheckOnly) { $uiArgs += '-CheckOnly' }
    Invoke-ChildScript -ScriptPath $LocalizationPath -Arguments $uiArgs
    Sync-SkillCommands -Mode $Mode
    if ($SkillsOnly) {
        Write-Host "Skill 同步完成。" -ForegroundColor Green
        exit 0
    }

    Write-Host ""
    Write-Host "同步插件" -ForegroundColor Cyan
    Sync-Plugins -Manifest $Manifest

    if ($CheckOnly) {
        Invoke-ChildScript `
            -ScriptPath $LocalizationPath `
            -Arguments @("-CheckOnly", "-NoPause")
    }
    else {
        Invoke-ChildScript `
            -ScriptPath $LocalizationPath `
            -Arguments @("-NoPause")
        $referenceArgs = @{ Update = $true }
        if (-not $SkipDesktopShortcuts) {
            $referenceArgs.DesktopRoot = [Environment]::GetFolderPath('DesktopDirectory')
        }
        & (Join-Path $PSScriptRoot 'lib\skill_reference.ps1') @referenceArgs
    }

    Write-Host ""
    Write-Host "Codex Skills 与插件同步完成。" -ForegroundColor Green
    Write-Host "重新打开 Codex 后加载新安装的能力。" -ForegroundColor DarkGray
}
catch {
    Write-Host ""
    Write-Host "同步失败：$($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
finally {
    if (-not $NoPause) {
        Write-Host ""
        [void](Read-Host "按 Enter 键关闭窗口")
    }
}
