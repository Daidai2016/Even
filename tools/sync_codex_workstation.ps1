# ==================================================
# Codex Workstation One-click Sync V1.4.2
# Windows PowerShell 5.1 / UTF-8 with BOM
# ==================================================

param(
    [switch]$CheckOnly,
    [switch]$SkipRepositoryUpdate,
    [switch]$NoPause
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
$ProjectPath = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$GitSyncPath = Join-Path $ProjectPath "tools\git_sync.ps1"
$CapabilitySyncPath = Join-Path $ProjectPath "tools\sync_codex_capabilities.ps1"


function Test-WorkstationReady {
    param([string]$Root)
    $gitDir = & git.exe -C $Root -c core.longpaths=true rev-parse --absolute-git-dir
    if ($LASTEXITCODE -or !$gitDir) { throw '无法读取当前克隆的信息。' }
    $guard = Join-Path $Root 'tools\lib\repository_guard.py'
    if (!(Test-Path -LiteralPath $guard -PathType Leaf)) { throw '缺少仓库保护脚本。' }
    $result = @(& python.exe -I -B $guard check-hooks)
    if ($LASTEXITCODE -eq 2) { return $false }
    if ($LASTEXITCODE -ne 0) {
        throw "无法确认 Git 提交和推送保护。请核对当前克隆的钩子配置，已保留原件。$($result -join ' ')"
    }
    if (!(Test-Path -LiteralPath $script:ReadyFile -PathType Leaf) -or
        [IO.File]::ReadAllText($script:ReadyFile) -cne 'accepted-v1') { return $false }
    $config = Get-Content -LiteralPath (Join-Path $Root 'tools\config\shortcut_config.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $entry = @($config.shortcuts | Where-Object type -eq 'codex_capability_sync')
    if ($entry.Count -ne 1) { throw '请检查一键部署与同步的快捷方式配置。' }
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    $folder = Join-Path (Join-Path $desktop $config.workspace.name) $entry[0].group
    $link = Join-Path $folder ($entry[0].name + '.lnk')
    if (!(Test-Path -LiteralPath $link -PathType Leaf)) { return $false }
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($link)
    return ($shortcut.WorkingDirectory -eq $Root -and
        $shortcut.Arguments.EndsWith(('"' + (Join-Path $Root 'tools\sync_codex_workstation.ps1') + '"'),[StringComparison]::OrdinalIgnoreCase) -and
        (Test-Path -LiteralPath (Join-Path $gitDir 'design-packages.json') -PathType Leaf))
}


function Invoke-SyncScript {
    param(
        [string]$ScriptPath,
        [string[]]$Arguments
    )

    if (-not (Test-Path -LiteralPath $ScriptPath -PathType Leaf)) {
        throw "缺少同步脚本：$ScriptPath"
    }

    & $script:PowerShellExe `
        -NoProfile `
        -ExecutionPolicy Bypass `
        -File $ScriptPath `
        @Arguments

    if ($LASTEXITCODE -ne 0) {
        throw "同步步骤失败：$(Split-Path -Leaf $ScriptPath)"
    }
}


try {
    $script:PowerShellExe = Join-Path $PSHOME 'powershell.exe'
    Write-Host '一键部署与同步' -ForegroundColor Cyan
    if ($CheckOnly) {
        Write-Host '只读检查本机能力，不更新仓库。'
        Invoke-SyncScript -ScriptPath $CapabilitySyncPath -Arguments @('-CheckOnly','-NoPause')
    } elseif ($SkipRepositoryUpdate) {
        Invoke-SyncScript -ScriptPath $CapabilitySyncPath -Arguments @('-NoPause')
    } else {
        . (Join-Path $PSScriptRoot 'lib\workstation_restore.ps1')
        Initialize-WorkstationBase $ProjectPath
        Invoke-SyncScript -ScriptPath $GitSyncPath -Arguments @('-NoPause')
        $migrationRepo = Start-McpMigration $ProjectPath
        $gitDir = & git.exe -C $ProjectPath -c core.longpaths=true rev-parse --absolute-git-dir
        if ($LASTEXITCODE -or !$gitDir) { throw '无法定位本机验收记录。' }
        $script:ReadyFile = Join-Path $gitDir 'design-workstation.ready'
        $firstSetup = !(Test-WorkstationReady -Root $ProjectPath)
        if (!$firstSetup) {
            Write-Host '已部署，正在同步 Skills 和插件。' -ForegroundColor Cyan
            Invoke-SyncScript -ScriptPath $CapabilitySyncPath -Arguments @('-NoPause')
        } else {
            if (Test-Path -LiteralPath $script:ReadyFile -PathType Leaf) {
                Remove-Item -LiteralPath $script:ReadyFile -ErrorAction Stop
            }
            Write-Host '新克隆或部署不完整，正在配置本机。' -ForegroundColor Cyan
            Invoke-SyncScript -ScriptPath (Join-Path $PSScriptRoot 'setup_codex_design_workstation.ps1') -Arguments @('-NoPause')
        }
    }
    if (!$CheckOnly -and !$SkipRepositoryUpdate) {
        & python.exe -I -B (Join-Path $PSScriptRoot 'lib\skill_preferences.py')
        if ($LASTEXITCODE -ne 0) { throw '技能部署已完成，速查表偏好同步未完成。' }
        Invoke-SyncScript -ScriptPath (Join-Path $migrationRepo 'scripts\migration.ps1') -Arguments @('Finish')
        if ($firstSetup) {
            [IO.File]::WriteAllText($script:ReadyFile, 'accepted-v1')
            Write-Host '首次部署的必需步骤已通过，已保存本机验收记录。' -ForegroundColor Green
        }
    }
    Write-Host '同步完成。请重开 Codex，选工具箱 3 复查环境及 MCP 待处理项。' -ForegroundColor Green
}
catch {
    Write-Host ""
    Write-Host "一键同步失败：$($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
finally {
    if (-not $NoPause) {
        Write-Host ""
        [void](Read-Host "按 Enter 键关闭窗口")
    }
}
