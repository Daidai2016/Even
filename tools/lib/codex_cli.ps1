# Codex CLI discovery and version check.
# Windows PowerShell 5.1 / UTF-8 with BOM

function Get-CodexVersionResult {
    param([string]$Executable = "codex")
    # Application includes both standalone .exe and npm .cmd launchers.
    # Resolve the actual launcher without relying on an npm installation path.
    $Command = Get-Command $Executable -CommandType Application `
        -ErrorAction SilentlyContinue | Select-Object -First 1

    $Result = [pscustomobject]@{
        Success = $false
        Status = "Failure"
        Value = "未安装或未加入 PATH"
        Path = ""
    }

    if ($null -eq $Command) {
        return $Result
    }

    $Result.Path = $Command.Path
    $Result.Value = "已安装，但无法读取版本"
    $PreviousPreference = $ErrorActionPreference
    $PSNativeCommandUseErrorActionPreference = $false

    try {
        # PowerShell 5.1 wraps stderr warnings in ErrorRecord objects.
        # Use the exit code and version line, not stderr presence, as evidence.
        $ErrorActionPreference = "Continue"
        $global:LASTEXITCODE = $null
        $Output = @(& $Result.Path --version 2>&1)
        $ExitCode = $global:LASTEXITCODE
        $Version = $Output | ForEach-Object { ([string]$_).Trim() } |
            Where-Object { $_ -match "^codex-cli\s+\d+\.\d+\.\d+(?:\S*)$" } |
            Select-Object -First 1

        if ($ExitCode -eq 0 -and -not [string]::IsNullOrWhiteSpace($Version)) {
            $Result.Success = $true
            $Result.Status = "Success"
            $Result.Value = $Version
        }
    }
    catch {
        # Keep an installed-but-unusable launcher distinct from a missing one.
        $Result.Value = "已安装，但无法读取版本"
    }
    finally {
        $ErrorActionPreference = $PreviousPreference
    }

    return $Result
}


# Read-only CLI lists v1.2.1. Never log the raw response.
function Read-CodexListJson {
    param([string]$CliPath, [string]$Folder, [string[]]$Query, [int]$TimeoutSeconds = 30)
    $scoped = $Query.Count -eq 5 -and ($Query -join ' ') -cmatch '\Aplugin list --marketplace [a-z0-9][a-z0-9_-]* --json\z'
    if (!$scoped -and ($Query -join ' ') -notin @('plugin list --json','plugin list --available --json',
            'plugin marketplace list --json','mcp list --json')) { throw '不支持的列表查询。' }
    $job = Start-Job -ArgumentList $CliPath,$Folder,($Query -join ' ') -ScriptBlock {
        param($cli,$workingDirectory,$command)
        Set-Location -LiteralPath $workingDirectory -ErrorAction Stop
        [Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
        $parts = $command.Split(' ')
        $result = @(& $cli @parts 2>$null)
        if ($LASTEXITCODE) { throw 'Codex 列表读取失败。' }
        $result -join [Environment]::NewLine
    }
    try {
        if (!(Wait-Job -Job $job -Timeout $TimeoutSeconds)) {
            throw [TimeoutException]::new("Codex $($Query[0]) 列表查询超过 $TimeoutSeconds 秒，请检查 CLI 和网络后重试。")
        }
        $text = Receive-Job -Job $job -ErrorAction Stop
        if (!$text) { throw 'Codex 未返回列表。' }
        return $text.Trim()
    } finally {
        Remove-Job -Job $job -Force -ErrorAction SilentlyContinue
    }
}


function Read-RemoteInstalledPlugins {
    # app-server refreshes .system skills on startup. Match the desktop build if installed.
    param([string]$CliPath)
    $cli = $CliPath
    # WindowsApps can expose a file that this user cannot execute. Only prefer
    # the desktop build after a successful launch. Never retry a failed RPC as local data.
    try {
        if (Get-Command Get-AppxPackage -ErrorAction SilentlyContinue) {
            $app = Get-AppxPackage -Name OpenAI.Codex -ErrorAction Stop | Select-Object -First 1
            if ($app.InstallLocation) {
                $binary = Join-Path $app.InstallLocation 'app\resources\codex.exe'
                if ($binary -ne $CliPath -and (Test-Path -LiteralPath $binary -PathType Leaf)) {
                    $desktop = Get-CodexVersionResult -Executable $binary
                    if ($desktop.Success) { $cli = $desktop.Path }
                }
            }
        }
    } catch {
        # Appx discovery is optional. The caller already checked the CLI on PATH.
        $cli = $CliPath
    }
    $result = & python.exe -I -B (Join-Path $PSScriptRoot 'remote_plugins.py') $cli
    if ($LASTEXITCODE) { throw '无法读取远程账户的已安装插件列表。' }
    return $result
}


function Get-RemotePluginStatus {
    param([string]$CliPath, [string[]]$Required)
    for ($attempt = 0; $attempt -lt 2; $attempt++) {
        $data = Read-RemoteInstalledPlugins -CliPath $CliPath | ConvertFrom-Json
        if ($data.installed -isnot [array]) { throw '远程插件列表格式异常。' }
        $ids = @($data.installed | ForEach-Object { $_.pluginId })
        $missing = @($Required | Where-Object { $_ -notin $ids })
        if (!$missing.Count -or $attempt) {
            return [pscustomobject]@{ Installed = $data.installed; Missing = $missing }
        }
        Write-Host '首次查询未找到部分远程插件，正在复查账户插件列表。'
    }
}
