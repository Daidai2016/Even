# ==========================================
# Codex Design 环境检查工具 V2.9.1
# Windows PowerShell 5.1 / UTF-8 with BOM
#
# 主要功能：
# - 检查 Windows 和 PowerShell
# - 检查 Git、Node.js、npm、Python、Codex、VS Code
# - 检查 VS Code 工作区配置
# - 检查 Adobe（正式版 / Beta） 和 JSX 目录
# - 逐项检查 Codex MCP 配置、启动命令、本机端口及 Illustrator 进程
# - 检查 Git 仓库和 GitHub 连接
# - 强制检查 GitHub 当前代理及其可达性
# - 区分插件缓存、显式启用和 manifest 健康状态
# - 自动生成环境检查报告
# - 每类运行日志只保留最近 30 份
#
# 安全说明：
# - 不显示或记录令牌真实值
# - 不显示或记录 API Key
# - 不显示或记录代理地址和代理凭据
# - 不向 MCP 发送业务请求
# - 不读取或修改 Illustrator 文档
# - 集成 codex-mcp 时另检查七项服务的初始化和工具列表
# - 不执行 force push、reset、clean 等 Git 操作
# ==========================================

param(
    [switch]$SkipRemoteCheck,
    [switch]$NoPause
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)

. (Join-Path $PSScriptRoot "lib\adobe_installation.ps1")

. (Join-Path $PSScriptRoot "lib\codex_cli.ps1")

$ProxyGuardScript = Join-Path `
    $PSScriptRoot `
    "lib\github_proxy_guard.ps1"

if (-not (Test-Path -LiteralPath $ProxyGuardScript -PathType Leaf)) {
    throw "缺少 GitHub 代理门禁：tools/lib/github_proxy_guard.ps1"
}

. $ProxyGuardScript


# ==========================================
# 创建标准检查结果
# ==========================================

function New-CheckResult {
    param(
        [string]$Value,

        [ValidateSet(
            "Success",
            "Warning",
            "Failure"
        )]
        [string]$Status
    )

    return [PSCustomObject]@{
        Value  = $Value
        Status = $Status
    }
}


# ==========================================
# 安全执行原生命令
#
# 作用：
# - 捕获标准输出和错误输出
# - 返回退出代码
# - 原生命令失败时不终止整个环境检查
# - 兼容 Windows PowerShell 5.1 和新版 PowerShell
# ==========================================

function Invoke-NativeCommandSafe {
    param(
        [Parameter(Mandatory = $true)]
        [string]$FilePath,

        [string[]]$Arguments = @()
    )

    $OldNativeErrorPreference = $null
    $HasNativeErrorPreference = $false

    $NativePreferenceVariable = Get-Variable `
        -Name "PSNativeCommandUseErrorActionPreference" `
        -ErrorAction SilentlyContinue

    if ($null -ne $NativePreferenceVariable) {
        $HasNativeErrorPreference = $true
        $OldNativeErrorPreference =
            $PSNativeCommandUseErrorActionPreference

        $PSNativeCommandUseErrorActionPreference = $false
    }

    try {
        $Output = @(
            & $FilePath @Arguments 2>&1
        )

        $ExitCode = $LASTEXITCODE

        if ($null -eq $ExitCode) {
            $ExitCode = 0
        }

        return [PSCustomObject]@{
            Output   = $Output
            ExitCode = [int]$ExitCode
            Threw    = $false
        }
    }
    catch {
        return [PSCustomObject]@{
            Output = @(
                [string]$_.Exception.Message
            )
            ExitCode = -1
            Threw    = $true
        }
    }
    finally {
        if ($HasNativeErrorPreference) {
            $PSNativeCommandUseErrorActionPreference =
                $OldNativeErrorPreference
        }
    }
}


# ==========================================
# 检查普通命令版本
# ==========================================

function Get-CommandVersionResult {
    param(
        [string]$CommandName,
        [string[]]$Arguments = @("--version")
    )

    $Command = Get-Command `
        $CommandName `
        -ErrorAction SilentlyContinue |
        Select-Object -First 1

    if ($null -eq $Command) {
        return New-CheckResult `
            -Value "未安装" `
            -Status "Failure"
    }

    $CommandResult = Invoke-NativeCommandSafe `
        -FilePath $Command.Source `
        -Arguments $Arguments

    if (
        $CommandResult.ExitCode -ne 0 -or
        $CommandResult.Output.Count -eq 0
    ) {
        return New-CheckResult `
            -Value "已安装，但无法读取版本" `
            -Status "Failure"
    }

    $FirstLine = (
        [string](
            $CommandResult.Output |
                Where-Object {
                    -not [string]::IsNullOrWhiteSpace(
                        [string]$_
                    )
                } |
                Select-Object -First 1
        )
    ).Trim()

    if ([string]::IsNullOrWhiteSpace($FirstLine)) {
        return New-CheckResult `
            -Value "已安装，但无版本信息" `
            -Status "Failure"
    }

    return New-CheckResult `
        -Value $FirstLine `
        -Status "Success"
}


# ==========================================
# 与验证器和提交钩子使用相同的解释器。
function Get-PythonVersionResult {
    $python = Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($python) {
        $result = Invoke-NativeCommandSafe -FilePath $python.Source -Arguments @('-I','-B','--version')
        $versionText = ($result.Output -join ' ').Trim()
        if ($result.ExitCode -eq 0 -and $versionText -match '^Python\s+(\d+\.\d+)' -and
            [version]$Matches[1] -ge [version]'3.9') {
            return New-CheckResult -Value $versionText -Status 'Success'
        }
    }
    return New-CheckResult -Value '需要可用的 python.exe 3.9 或更高版本' -Status 'Failure'
}


# 从候选路径中查找第一个有效路径
# ==========================================

function Find-FirstExistingPath {
    param(
        [string[]]$Candidates
    )

    foreach ($Candidate in $Candidates) {
        if ([string]::IsNullOrWhiteSpace($Candidate)) {
            continue
        }

        if (
            Test-Path `
                -LiteralPath $Candidate
        ) {
            return (
                Resolve-Path `
                    -LiteralPath $Candidate
            ).Path
        }
    }

    return "未找到"
}


# ==========================================
# 检查环境变量是否存在
#
# 只返回存在状态。
# 不显示、不记录、不验证变量真实值。
# ==========================================

function Test-EnvironmentVariableExists {
    param(
        [string]$VariableName
    )

    $ProcessValue = $null
    $UserValue = $null
    $MachineValue = $null

    try {
        $ProcessValue = [Environment]::GetEnvironmentVariable(
            $VariableName,
            [System.EnvironmentVariableTarget]::Process
        )
    }
    catch {
        $ProcessValue = $null
    }

    try {
        $UserValue = [Environment]::GetEnvironmentVariable(
            $VariableName,
            [System.EnvironmentVariableTarget]::User
        )
    }
    catch {
        $UserValue = $null
    }

    try {
        $MachineValue = [Environment]::GetEnvironmentVariable(
            $VariableName,
            [System.EnvironmentVariableTarget]::Machine
        )
    }
    catch {
        $MachineValue = $null
    }

    $Exists = $false

    if (
        -not [string]::IsNullOrWhiteSpace(
            [string]$ProcessValue
        )
    ) {
        $Exists = $true
    }

    if (
        -not [string]::IsNullOrWhiteSpace(
            [string]$UserValue
        )
    ) {
        $Exists = $true
    }

    if (
        -not [string]::IsNullOrWhiteSpace(
            [string]$MachineValue
        )
    ) {
        $Exists = $true
    }

    # 主动清除局部变量引用。

    $ProcessValue = $null
    $UserValue = $null
    $MachineValue = $null

    return $Exists
}


# ==========================================
# 检查 TCP 端口
#
# 仅建立本机 TCP 连接测试。
# 不发送 HTTP、MCP 或 Illustrator 指令。
# ==========================================

function Test-TcpPort {
    param(
        [string]$ComputerName,
        [int]$Port,
        [int]$TimeoutMilliseconds = 800
    )

    $TcpClient = New-Object `
        System.Net.Sockets.TcpClient

    $AsyncResult = $null

    try {
        $AsyncResult = $TcpClient.BeginConnect(
            $ComputerName,
            $Port,
            $null,
            $null
        )

        $ConnectedInTime =
            $AsyncResult.AsyncWaitHandle.WaitOne(
                $TimeoutMilliseconds,
                $false
            )

        if (-not $ConnectedInTime) {
            return $false
        }

        $TcpClient.EndConnect($AsyncResult)

        return $TcpClient.Connected
    }
    catch {
        return $false
    }
    finally {
        if (
            $null -ne $AsyncResult -and
            $null -ne $AsyncResult.AsyncWaitHandle
        ) {
            $AsyncResult.AsyncWaitHandle.Close()
        }

        $TcpClient.Close()
    }
}


# ==========================================
# 添加普通报告行
# ==========================================

# 不让单项 CLI 查询阻塞整份报告，输出只在内存中解析。
function Read-CodexMcpList {
    try {
        Read-CodexListJson -CliPath $CodexVersion.Path -Folder $ProjectPath -Query @('mcp','list','--json') -TimeoutSeconds 15
    } catch [TimeoutException] {
        Add-Report "  MCP 查询超过 15 秒，已停止此项。"
        throw
    }
}

function Add-Report {
    param(
        [string]$Text
    )

    [void]$script:Report.Add($Text)
}


# ==========================================
# 添加带状态的报告行并统计
# ==========================================

function Add-Status {
    param(
        [string]$Name,
        [string]$Value,

        [ValidateSet(
            "Success",
            "Warning",
            "Failure"
        )]
        [string]$Status
    )

    switch ($Status) {
        "Success" {
            $script:SuccessCount++
            Add-Report "✓ $Name：$Value"
        }

        "Warning" {
            $script:WarningCount++
            Add-Report "⚠ $Name：$Value"
        }

        "Failure" {
            $script:FailCount++
            Add-Report "❌ $Name：$Value"
        }
    }
}


# ==========================================
# 主程序
# ==========================================

try {
    # --------------------------------------
    # 动态计算项目路径
    # --------------------------------------

    $ProjectPath = (
        Resolve-Path `
            -LiteralPath (
                Join-Path $PSScriptRoot ".."
            )
    ).Path

    Set-Location -LiteralPath $ProjectPath


    # --------------------------------------
    # 日志目录
    # --------------------------------------

    $LogsPath = & (Join-Path $PSScriptRoot 'cleanup_runtime_logs.ps1') -PathOnly

    if (
        -not (
            Test-Path `
                -LiteralPath $LogsPath `
                -PathType Container
        )
    ) {
        New-Item `
            -ItemType Directory `
            -Path $LogsPath `
            -Force |
            Out-Null
    }

    $Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"

    $LogFile = Join-Path `
        $LogsPath `
        "environment_check_$Timestamp.txt"


    # --------------------------------------
    # 初始化报告和统计
    # --------------------------------------

    $Report = New-Object `
        "System.Collections.Generic.List[string]"

    $SuccessCount = 0
    $WarningCount = 0
    $FailCount = 0


    # --------------------------------------
    # 报告标题
    # --------------------------------------

    Add-Report "Codex Design 环境检查 V2.9.1"
    Add-Report "========================================"
    Add-Report "检查时间：$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
    Add-Report "项目目录：$ProjectPath"
    Add-Report ""


    # ======================================
    # 系统环境
    # ======================================

    $OS = Get-CimInstance `
        Win32_OperatingSystem `
        -ErrorAction Stop

    $PowerShellVersion =
        $PSVersionTable.PSVersion.ToString()

    Add-Report "系统"
    Add-Report "----------------------------------------"

    Add-Status `
        -Name "Windows" `
        -Value "$($OS.Caption) $($OS.Version)" `
        -Status "Success"

    Add-Status `
        -Name "PowerShell" `
        -Value $PowerShellVersion `
        -Status "Success"

    Add-Report ""


    # ======================================
    # 开发工具
    # ======================================

    $GitVersion = Get-CommandVersionResult `
        -CommandName "git"

    $NodeVersion = Get-CommandVersionResult `
        -CommandName "node"

    $NpmVersion = Get-CommandVersionResult `
        -CommandName "npm.cmd"

    $PythonVersion = Get-PythonVersionResult

    $CodexVersion = Get-CodexVersionResult

    $VSCodeVersion = Get-CommandVersionResult `
        -CommandName "code"

    Add-Report "开发工具"
    Add-Report "----------------------------------------"

    Add-Status `
        -Name "Git" `
        -Value $GitVersion.Value `
        -Status $GitVersion.Status

    Add-Status `
        -Name "Node.js" `
        -Value $NodeVersion.Value `
        -Status $NodeVersion.Status

    Add-Status `
        -Name "npm" `
        -Value $NpmVersion.Value `
        -Status $NpmVersion.Status

    Add-Status `
        -Name "Python" `
        -Value $PythonVersion.Value `
        -Status $PythonVersion.Status

    Add-Status `
        -Name "Codex" `
        -Value $CodexVersion.Value `
        -Status $CodexVersion.Status

    Add-Status `
        -Name "VS Code" `
        -Value $VSCodeVersion.Value `
        -Status $VSCodeVersion.Status

    Add-Report ""


    # ======================================
    # Codex 插件状态
    # ======================================

    Add-Report "Codex插件"
    Add-Report "----------------------------------------"

    $ProjectCodexConfigPath = Join-Path `
        $ProjectPath `
        ".codex\config.toml"
    $ProjectHooksManifestPath = Join-Path `
        $ProjectPath `
        ".codex\hooks.json"
    $RequiredHookFiles = @(
        (Join-Path $ProjectPath ".codex\hooks\pre_tool_use_policy.ps1"),
        (Join-Path $ProjectPath ".codex\hooks\post_tool_use_validate_v1.1.0.ps1")
    )

    if (Test-Path -LiteralPath $ProjectCodexConfigPath -PathType Leaf) {
        Add-Status `
            -Name "项目Codex配置" `
            -Value "已部署" `
            -Status "Success"
    }
    else {
        Add-Status `
            -Name "项目Codex配置" `
            -Value "缺失" `
            -Status "Failure"
    }

    $HooksHealthy = Test-Path `
        -LiteralPath $ProjectHooksManifestPath `
        -PathType Leaf

    foreach ($HookFile in $RequiredHookFiles) {
        if (-not (Test-Path -LiteralPath $HookFile -PathType Leaf)) {
            $HooksHealthy = $false
        }
    }

    if ($HooksHealthy) {
        try {
            [void](
                Get-Content `
                    -LiteralPath $ProjectHooksManifestPath `
                    -Raw `
                    -Encoding UTF8 |
                    ConvertFrom-Json
            )
        }
        catch {
            $HooksHealthy = $false
        }
    }

    Add-Status `
        -Name "安全Hooks" `
        -Value $(if ($HooksHealthy) { "已部署且清单有效" } else { "缺失或清单无效" }) `
        -Status $(if ($HooksHealthy) { "Success" } else { "Failure" })

    $UserProfilePath = [Environment]::GetFolderPath("UserProfile")

    if ([string]::IsNullOrWhiteSpace($UserProfilePath)) {
        $UserProfilePath = [string]$env:USERPROFILE
    }

    $CodexHomePath = Join-Path $UserProfilePath ".codex"
    $PluginCachePath = Join-Path $CodexHomePath "plugins\cache"
    $CachedPluginNames = New-Object `
        "System.Collections.Generic.HashSet[string]" `
        ([System.StringComparer]::OrdinalIgnoreCase)

    if (Test-Path -LiteralPath $PluginCachePath -PathType Container) {
        foreach ($ManifestFile in @(
            Get-ChildItem `
                -LiteralPath $PluginCachePath `
                -Recurse `
                -Force `
                -Filter "plugin.json" `
                -File `
                -ErrorAction SilentlyContinue |
                Where-Object {
                    $_.DirectoryName -match "[\\/]\.codex-plugin$"
                }
        )) {
            try {
                $ManifestData = Get-Content `
                    -LiteralPath $ManifestFile.FullName `
                    -Raw `
                    -Encoding UTF8 |
                    ConvertFrom-Json

                if (-not [string]::IsNullOrWhiteSpace(
                    [string]$ManifestData.name
                )) {
                    [void]$CachedPluginNames.Add(
                        [string]$ManifestData.name
                    )
                }
            }
            catch {
                # 单个缓存 manifest 异常不暴露路径。
            }
        }
    }

    $InstalledPlugins = @()
    $PluginQuerySucceeded = $false
    $LocalComplete = $true
    $RemoteComplete = $false
    if ($CodexVersion.Success) {
        $listArgs = @{ CliPath = $CodexVersion.Path; Folder = $ProjectPath; TimeoutSeconds = 15 }
        try {
            $catalog = Read-CodexListJson @listArgs -Query @('plugin','marketplace','list','--json') | ConvertFrom-Json
            if ($catalog.marketplaces -isnot [array]) { throw '本地市场列表格式异常。' }
            foreach ($market in $catalog.marketplaces) {
                if ($market.name -eq 'openai-curated-remote') { continue }
                try {
                    $query = @('plugin','list','--marketplace',$market.name,'--json')
                    $local = Read-CodexListJson @listArgs -Query $query | ConvertFrom-Json
                    if ($local.installed -isnot [array]) { throw '插件列表格式异常。' }
                    $InstalledPlugins += $local.installed
                    if ($market.name -eq 'codex-design') { $PluginQuerySucceeded = $true }
                } catch { $LocalComplete = $false }
            }
        } catch { $LocalComplete = $false }
        if (!$LocalComplete) {
            Add-Status -Name '本地插件市场' -Value '部分查询失败或超时，统计仅含已确认项' -Status Warning
        }
        if ($SkipRemoteCheck) {
            Add-Report '远程插件：已按参数跳过在线核验。'
        } else {
            try {
                $config = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'config\codex_capabilities.json') -Raw -Encoding UTF8 | ConvertFrom-Json
                $required = @($config.managedPlugins | Where-Object { $_ -like '*@openai-curated-remote' })
                if (!$required.Count) { throw '缺少远程插件清单。' }
                $account = Get-RemotePluginStatus -CliPath $CodexVersion.Path -Required $required
                $InstalledPlugins += $account.Installed
                $RemoteComplete = $true
                $confirmed = $required.Count - $account.Missing.Count
                $enabled = @($account.Installed | Where-Object { $_.pluginId -in $required -and $_.enabled }).Count
                $summary = "在线核验 $confirmed/$($required.Count) 个受管插件，已启用 $enabled 个"
                if ($account.Missing.Count) { $summary += "，未确认：$($account.Missing -join ', ')" }
                Add-Status -Name '远程插件' -Value $summary -Status $(if ($account.Missing.Count) { 'Warning' } else { 'Success' })
            } catch {
                Add-Status -Name '远程插件' -Value '未完成在线核验，请检查能力清单、Codex 登录和网络' -Status Warning
            }
        }
    }

    Add-Status `
        -Name "插件缓存" `
        -Value "$($CachedPluginNames.Count) 个可识别插件包" `
        -Status "Success"

    if ($CodexVersion.Success) {
        $EnabledPlugins = @(
            $InstalledPlugins | Where-Object { $_.enabled -eq $true }
        )

        $scope = if ($RemoteComplete -and $LocalComplete) { "插件安装" } else { "插件安装（已确认部分）" }
        Add-Status `
            -Name $scope `
            -Value "$($InstalledPlugins.Count) 个已安装，$($EnabledPlugins.Count) 个已启用" `
            -Status "Success"

    }

    if ($PluginQuerySucceeded) {
        $WorkspacePlugins = @(
            [pscustomobject]@{
                Name = "项目工作流插件"
                PluginId = "codex-design-workflows@codex-design"
            },
            [pscustomobject]@{
                Name = "项目视觉插件"
                PluginId = "codex-design-visuals@codex-design"
            }
        )

        foreach ($ExpectedPlugin in $WorkspacePlugins) {
            $WorkspacePlugin = @(
                $InstalledPlugins |
                    Where-Object {
                        $_.pluginId -eq $ExpectedPlugin.PluginId
                    }
            )

            if ($WorkspacePlugin.Count -gt 0 -and $WorkspacePlugin[0].enabled -eq $true) {
                Add-Status `
                    -Name $ExpectedPlugin.Name `
                    -Value "已安装并启用" `
                    -Status "Success"
            }
            else {
                Add-Status `
                    -Name $ExpectedPlugin.Name `
                    -Value $(if ($WorkspacePlugin.Count) { "已安装，未启用" } else { "未安装" }) `
                    -Status "Warning"
            }
        }
    }
    else {
        $scope = if ($RemoteComplete -and $LocalComplete) { "插件安装" } else { "插件安装（已确认部分）" }
        Add-Status `
            -Name $scope `
            -Value "Codex CLI 当前无法读取插件状态" `
            -Status "Warning"
    }

    Add-Report "插件授权：按连接器或 MCP 独立管理；本检查不读取凭据。"
    Add-Report ""


    # ======================================
    # VS Code 工作区
    # ======================================

    $VSCodeFolder = Join-Path `
        $ProjectPath `
        ".vscode"

    Add-Report "VS Code 工作区"
    Add-Report "----------------------------------------"

    $VSCodeFiles = @(
        "extensions.json",
        "settings.json",
        "tasks.json",
        "launch.json"
    )

    foreach ($FileName in $VSCodeFiles) {
        $ConfigPath = Join-Path `
            $VSCodeFolder `
            $FileName

        if (
            Test-Path `
                -LiteralPath $ConfigPath `
                -PathType Leaf
        ) {
            Add-Status `
                -Name "VS Code配置" `
                -Value "$FileName：存在" `
                -Status "Success"
        }
        else {
            Add-Status `
                -Name "VS Code配置" `
                -Value "$FileName：缺失" `
                -Status "Failure"
        }
    }

    Add-Report ""


    # ======================================
    # Adobe（正式版 / Beta）
    # ======================================

    $PhotoshopInstallation = Get-AdobeInstallation -Product Photoshop
    $IllustratorInstallation = Get-AdobeInstallation -Product Illustrator
    $PhotoshopPath = $PhotoshopInstallation.Path
    $IllustratorPath = $IllustratorInstallation.Path

    Add-Report "Adobe（正式版 / Beta）"
    Add-Report "----------------------------------------"

    if ([string]::IsNullOrWhiteSpace($PhotoshopPath)) {
        Add-Status `
            -Name "Photoshop" `
            -Value "未找到" `
            -Status "Warning"
    }
    else {
        Add-Status `
            -Name "Photoshop" `
            -Value $PhotoshopPath `
            -Status "Success"
    }

    if ([string]::IsNullOrWhiteSpace($IllustratorPath)) {
        Add-Status `
            -Name "Illustrator" `
            -Value "未找到" `
            -Status "Warning"
    }
    else {
        Add-Status `
            -Name "Illustrator" `
            -Value $IllustratorPath `
            -Status "Success"
    }


    # --------------------------------------
    # Adobe 脚本目录
    # --------------------------------------

    $PhotoshopJSXPath = $PhotoshopInstallation.ScriptsPath
    $IllustratorJSXPath = $IllustratorInstallation.ScriptsPath

    if (
        -not [string]::IsNullOrWhiteSpace(
            $PhotoshopJSXPath
        ) -and
        (
            Test-Path `
                -LiteralPath $PhotoshopJSXPath `
                -PathType Container
        )
    ) {
        Add-Status `
            -Name "Photoshop JSX目录" `
            -Value $PhotoshopJSXPath `
            -Status "Success"
    }
    else {
        Add-Status `
            -Name "Photoshop JSX目录" `
            -Value "缺失" `
            -Status "Warning"
    }

    if (
        -not [string]::IsNullOrWhiteSpace(
            $IllustratorJSXPath
        ) -and
        (
            Test-Path `
                -LiteralPath $IllustratorJSXPath `
                -PathType Container
        )
    ) {
        Add-Status `
            -Name "Illustrator JSX目录" `
            -Value $IllustratorJSXPath `
            -Status "Success"
    }
    else {
        Add-Status `
            -Name "Illustrator JSX目录" `
            -Value "缺失" `
            -Status "Warning"
    }

    foreach ($Product in @("Photoshop", "Illustrator")) {
        $Installation = if ($Product -eq "Photoshop") { $PhotoshopInstallation } else { $IllustratorInstallation }
        $PluginPath = $Installation.PluginsPath
        Add-Status -Name "$Product 插件目录" `
            -Value $(if ($PluginPath) { $PluginPath } else { "未找到" }) `
            -Status $(if ($PluginPath) { "Success" } else { "Warning" })
    }

    Add-Report ""


    # ======================================
    # Codex MCP. Never log raw CLI output, URLs, arguments or environment values.
    # ======================================

    Add-Report "MCP（Codex 当前工作区）"
    Add-Report "----------------------------------------"
    $illustratorRunning = [bool](Get-Process -Name Illustrator -ErrorAction SilentlyContinue)
    Add-Status -Name 'Illustrator 进程' -Value $(if ($illustratorRunning) {'运行中'} else {'未启动'}) -Status $(if ($illustratorRunning) {'Success'} else {'Warning'})

    function Add-McpStatus {
        param($Server)
        $name = [string]$Server.name
        if ($name -notmatch '^[\w.:-]+$') { $name = '未识别名称' }
        if ($Server.enabled -eq $false) {
            if ($name -eq 'codex_app') {
                Add-Report '  codex_app：系统默认禁用，保留桌面版默认设置'
            } else {
                Add-Report "  $name：已停用，保留现有设置"
            }
            return
        }
        $audit = $desktopAudit.$name
        if ($audit -and $audit.state -in 'missing','fault','ok') {
            switch ($audit.state) {
                'missing' { Add-Status -Name $name -Value "缺少配置：$($audit.detail)" -Status Warning }
                'fault' { Add-Status -Name $name -Value "运行故障：$($audit.detail)" -Status Failure }
                'ok' { Add-Status -Name $name -Value "已启用，$($audit.detail)" -Status Success }
            }
            return
        }
        $transport = $Server.transport
        $status = 'Success'
        $details = @('已启用')
        $appNotRunning = $false
        if ($audit.state -eq 'custom') { $details += '自定义配置' }
        switch ($transport.type) {
            'streamable_http' {
                $uri = [Uri]$transport.url
                if (!$uri.IsAbsoluteUri -or $uri.Scheme -notin @('http','https')) { throw 'Invalid endpoint' }
                if ($uri.DnsSafeHost -in @('localhost','127.0.0.1','::1')) {
                    if (Test-TcpPort -ComputerName $uri.DnsSafeHost -Port $uri.Port) {
                        $details += "本机端口 $($uri.Port) 可连接"
                    } else {
                        $details += "本机端口 $($uri.Port) 未连通"
                        $status = 'Warning'
                        $appProcess = switch -Regex ($name) {
                            '^qitu$' { 'Qitu' }
                            '^eagle$' { 'Eagle' }
                            '^adobe_illustrator$' { 'Illustrator' }
                            default { $null }
                        }
                        if ($appProcess -and !(Get-Process -Name $appProcess -ErrorAction SilentlyContinue)) {
                            $details += '应用未启动'
                            $appNotRunning = $true
                        }
                    }
                } else { $details += '仅检查配置，未连接远程地址' }
                $variables = @($transport.bearer_token_env_var)
                if ($transport.env_http_headers) {
                    $variables += @($transport.env_http_headers.PSObject.Properties | ForEach-Object { $_.Value })
                }
                foreach ($variable in $variables) {
                    if (!$variable) { continue }
                    if (Test-EnvironmentVariableExists -VariableName $variable) {
                        $details += '认证变量已配置'
                    } else {
                        $details += '认证变量未配置'
                        $status = 'Warning'
                    }
                }
            }
            'stdio' {
                $command = [string]$transport.command
                $cwd = [string]$transport.cwd
                if (!$cwd) { $cwd = $ProjectPath }
                if ($cwd -match '^[\\/]{2}' -or $command -match '^[\\/]{2}') {
                    $details += '非本机路径，未检查'
                    $status = 'Warning'
                    break
                }
                if (!(Test-Path -LiteralPath $cwd -PathType Container)) {
                    $details += '工作目录缺失'
                    $status = 'Warning'
                }
                $found = $false
                if ($command -match '[\\/]') {
                    if (![IO.Path]::IsPathRooted($command)) { $command = Join-Path $cwd $command }
                    $found = Test-Path -LiteralPath $command -PathType Leaf
                } elseif ($command -match '^[\w.-]+$') {
                    $found = [bool](Get-Command -Name $command -CommandType Application -ErrorAction SilentlyContinue)
                }
                if ($found) { $details += 'stdio 启动程序存在' }
                else { $details += 'stdio 启动程序未找到'; $status = 'Warning' }
            }
            default { $details += '未识别传输方式'; $status = 'Warning' }
        }
        if ($status -eq 'Warning') {
            if ($details -contains '认证变量未配置' -or $appNotRunning) {
                if ($details -contains '认证变量未配置') { $details = @('缺少配置') + $details }
            }
            elseif ($details -notcontains '非本机路径，未检查') {
                $details = @('运行故障') + $details
                $status = 'Failure'
            }
        }
        Add-Status -Name $name -Value (($details | Select-Object -Unique) -join '，') -Status $status
    }

    $servers = @()
    $listed = $false
    try {
        if (!$CodexVersion.Path) { throw 'Missing CLI' }
        $json = Read-CodexMcpList
        if (!$json.StartsWith('[')) { throw 'Invalid list' }
        $servers = @((ConvertFrom-Json -InputObject $json -ErrorAction Stop) | Where-Object { $_ })
        $listed = $true
    } catch {
        Add-Status -Name 'MCP 列表' -Value '无法读取，请检查 Codex CLI 和工作区配置' -Status Failure
    } finally { $json = $null }

    $desktopAudit = $null
    $mcpRepo = $null
    $locator = Join-Path $PSScriptRoot 'lib\mcp_repository.ps1'
    if (Test-Path -LiteralPath $locator) {
        try {
            . $locator
            $mcpRepo = Resolve-McpRepository
        } catch { Add-Status -Name 'codex-mcp' -Value '仓库校验失败，仅执行兼容检查' -Status Warning }
    }
    if ($listed) {
        try {
            if ($mcpRepo) {
                $result = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $mcpRepo 'scripts\manage.ps1') Audit
            } else {
                $result = & python.exe -I -B (Join-Path $PSScriptRoot 'lib\desktop_mcp.py') audit
            }
            if ($LASTEXITCODE) { throw 'audit failed' }
            $desktopAudit = $result | ConvertFrom-Json
        } catch {
            Add-Status -Name '桌面 MCP' -Value '运行故障：无法完成应用和认证检查' -Status Failure
        }
    }
    foreach ($server in $servers) {
        try { Add-McpStatus $server }
        catch { Add-Status -Name 'MCP' -Value '单项配置无法解析，已继续检查其他服务' -Status Warning }
    }
    if ($listed) {
        $projectConfig = Join-Path $ProjectPath '.codex\config.toml'
        if (Test-Path -LiteralPath $projectConfig) {
            foreach ($line in (Get-Content -LiteralPath $projectConfig -Encoding UTF8)) {
                if ($line -match '^\s*\[mcp_servers\.([\w-]+)\]' -and $Matches[1] -notin @($servers.name)) {
                    Add-Status -Name $Matches[1] -Value '项目已声明，当前 CLI 未加载' -Status Failure
                }
            }
        }
        foreach ($app in 'eagle','qitu','adobe_illustrator','snow-shot','node_repl','cua_repl','infinite-canvas') {
            if ($app -notin @($servers.name)) {
                $reason = if ($desktopAudit.$app.detail) { $desktopAudit.$app.detail } else { '请启动应用及其 MCP 服务后运行菜单 2' }
                Add-Status -Name $app -Value "缺少配置：$reason" -Status Warning
            }
        }
        $disabled = @($servers | Where-Object { $_.enabled -eq $false }).Count
        Add-Report "共 $($servers.Count) 项，启用 $($servers.Count - $disabled) 项，禁用 $disabled 项。未执行 MCP 业务调用。"
    }
    if ($mcpRepo) {
        Add-Report 'codex-mcp · 初始化与工具列表'
        try {
            $checks = @(& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $mcpRepo 'scripts\manage.ps1') Test 2>$null)
            $probeCode = $LASTEXITCODE
        } catch { $checks = @(); $probeCode = 1 }
        $seen = @{}
        foreach ($line in $checks) {
            if ($line -match '^(node_repl|snow-shot|blender|affinity|qitu|eagle|adobe_illustrator)\s+(OK tools=\d+(?: heartbeat=(?:True|False))?|(?:FAIL|SKIP) [a-zA-Z0-9_ -]+)$') {
                $service = $Matches[1]
                $detail = $Matches[2]
                $seen[$service] = $true
                $state = if ($detail.StartsWith('OK') -and !$detail.EndsWith('False')) { 'Success' } else { 'Warning' }
                Add-Status -Name "MCP / $service" -Value $detail -Status $state
            }
        }
        if ($seen.Count -ne 7 -or $probeCode) {
            Add-Status -Name 'codex-mcp' -Value '部分服务不可用，运行工具箱 4 → 1 查看' -Status Warning
        }
    } else {
        Add-Report '未接入 codex-mcp，保留原环境检查。可从 4 → 2 安装。'
    }
    $desktopAudit = $null
    $servers = $null
    $server = $null
    Add-Report ""

    # ======================================
    # Git 仓库与 GitHub
    # ======================================

    $ProxyGuardResult = $null

    Add-Report "Git"
    Add-Report "----------------------------------------"

    $GitCommand = Get-Command `
        "git" `
        -ErrorAction SilentlyContinue |
        Select-Object -First 1

    if ($null -eq $GitCommand) {
        Add-Status `
            -Name "Git状态" `
            -Value "无法检查：未安装 Git" `
            -Status "Failure"

        Add-Status `
            -Name "GitHub连接" `
            -Value "无法检查：未安装 Git" `
            -Status "Failure"
    }
    else {
        $RepositoryResult =
            Invoke-NativeCommandSafe `
                -FilePath $GitCommand.Source `
                -Arguments @(
                    "rev-parse",
                    "--is-inside-work-tree"
                )

        $RepositoryText = (
            [string](
                $RepositoryResult.Output |
                    Select-Object -First 1
            )
        ).Trim()

        if (
            $RepositoryResult.ExitCode -ne 0 -or
            $RepositoryText -ne "true"
        ) {
            Add-Status `
                -Name "Git状态" `
                -Value "当前目录不是有效 Git 仓库" `
                -Status "Failure"

            Add-Status `
                -Name "GitHub连接" `
                -Value "未执行：当前目录不是有效 Git 仓库" `
                -Status "Failure"
        }
        else {
            $GitAutoCrlfResult =
                Invoke-NativeCommandSafe `
                    -FilePath $GitCommand.Source `
                    -Arguments @(
                        "config",
                        "--local",
                        "--get",
                        "core.autocrlf"
                    )

            $GitEolResult =
                Invoke-NativeCommandSafe `
                    -FilePath $GitCommand.Source `
                    -Arguments @(
                        "config",
                        "--local",
                        "--get",
                        "core.eol"
                    )

            $GitSafeCrlfResult =
                Invoke-NativeCommandSafe `
                    -FilePath $GitCommand.Source `
                    -Arguments @(
                        "config",
                        "--local",
                        "--get",
                        "core.safecrlf"
                    )

            $GitAutoCrlf = (
                [string]($GitAutoCrlfResult.Output -join "")
            ).Trim().ToLowerInvariant()

            $GitEol = (
                [string]($GitEolResult.Output -join "")
            ).Trim().ToLowerInvariant()

            $GitSafeCrlf = (
                [string]($GitSafeCrlfResult.Output -join "")
            ).Trim().ToLowerInvariant()

            if (
                $GitAutoCrlf -eq "false" -and
                $GitEol -eq "lf" -and
                $GitSafeCrlf -eq "true"
            ) {
                Add-Status `
                    -Name "Git换行配置" `
                    -Value "当前仓库已固定" `
                    -Status "Success"
            }
            else {
                Add-Status `
                    -Name "Git换行配置" `
                    -Value "当前仓库尚未固定" `
                    -Status "Warning"
            }

            $GitStatusResult =
                Invoke-NativeCommandSafe `
                    -FilePath $GitCommand.Source `
                    -Arguments @(
                        "-c", "core.longpaths=true", "status",
                        "--porcelain"
                    )

            if ($GitStatusResult.ExitCode -ne 0) {
                Add-Status `
                    -Name "Git状态" `
                    -Value "检查失败" `
                    -Status "Failure"
            }
            elseif ($GitStatusResult.Output.Count -gt 0) {
                Add-Status `
                    -Name "Git状态" `
                    -Value "发现本地修改（需要提交）" `
                    -Status "Warning"
            }
            else {
                Add-Status `
                    -Name "Git状态" `
                    -Value "工作区干净" `
                    -Status "Success"
            }


            # ----------------------------------
            # 检查 origin 是否存在
            # ----------------------------------

            $RemoteResult =
                Invoke-NativeCommandSafe `
                    -FilePath $GitCommand.Source `
                    -Arguments @(
                        "remote",
                        "get-url",
                        "origin"
                    )

            if ($RemoteResult.ExitCode -ne 0) {
                Add-Status `
                    -Name "GitHub连接" `
                    -Value "未发现 origin 远程仓库" `
                    -Status "Failure"
            }
            else {
                $ProxyGuardResult = Test-GitHubProxyGuard `
                    -ProjectPath $ProjectPath

                if (-not $ProxyGuardResult.Success) {
                    Add-Status `
                        -Name "GitHub连接" `
                        -Value "未执行：$($ProxyGuardResult.Message)" `
                        -Status "Warning"
                }
                elseif ($SkipRemoteCheck) {
                    Add-Status `
                        -Name "GitHub连接" `
                        -Value "已跳过远程连接；代理门禁已通过" `
                        -Status "Success"
                }
                else {
                    $PreviousGitPrompt =
                        $env:GIT_TERMINAL_PROMPT

                    $env:GIT_TERMINAL_PROMPT = "0"

                    try {
                        . (Join-Path $PSScriptRoot 'lib\git_network.ps1')
                        Invoke-GitRead -ProjectPath $ProjectPath -Action ls-remote -GitArgs @('--exit-code','origin','refs/heads/main') | Out-Null
                        $remoteAvailable = $true
                    } catch { $remoteAvailable = $false }
                    finally {
                        $env:GIT_TERMINAL_PROMPT =
                            $PreviousGitPrompt
                    }

                    if ($remoteAvailable) {
                        Add-Status `
                            -Name "GitHub连接" `
                            -Value "正常（已强制通过代理）" `
                            -Status "Success"
                    }
                    else {
                        Add-Status `
                            -Name "GitHub连接" `
                            -Value "暂时无法连接（代理已验证；请检查登录或 GitHub 状态）" `
                            -Status "Warning"
                    }
                }
            }
        }
    }

    Add-Report ""


    # ======================================
    # GitHub 网络代理
    # ======================================

    Add-Report "网络"
    Add-Report "----------------------------------------"

    if ($null -eq $ProxyGuardResult) {
        Add-Status `
            -Name "GitHub代理" `
            -Value "未完成检查" `
            -Status "Warning"
    }
    elseif ($ProxyGuardResult.Success) {
        Add-Status `
            -Name "GitHub代理" `
            -Value "已通过脱敏检查（$($ProxyGuardResult.Source)）" `
            -Status "Success"
    }
    else {
        Add-Status `
            -Name "GitHub代理" `
            -Value $ProxyGuardResult.Message `
            -Status "Warning"
    }

    Add-Report ""


    # ======================================
    # 日志管理
    #
    # 先创建本次日志占位文件，
    # 确保本次报告计入最近 30 份。
    # ======================================

    New-Item `
        -ItemType File `
        -Path $LogFile `
        -Force |
        Out-Null

    $LogCleanupResult = & (Join-Path $PSScriptRoot 'cleanup_runtime_logs.ps1') -PassThru
    Add-Report "日志管理"
    Add-Report "----------------------------------------"

    if ($LogCleanupResult.Warnings.Count -eq 0) {
        Add-Status `
            -Name "日志保留规则" `
            -Value "每类保留最近 30 份；本次删除 $($LogCleanupResult.TotalRemoved) 份" `
            -Status "Success"
    }
    else {
        Add-Status `
            -Name "日志保留规则" `
            -Value "已执行，但存在 $($LogCleanupResult.Warnings.Count) 条清理警告" `
            -Status "Warning"
    }

    foreach ($Detail in $LogCleanupResult.Details) {
        Add-Report "  $Detail"
    }

    foreach ($CleanupWarning in $LogCleanupResult.Warnings) {
        Add-Report "  ⚠ $CleanupWarning"
    }

    Add-Report ""


    # ======================================
    # 检查摘要
    # ======================================

    Add-Report "检查摘要"
    Add-Report "----------------------------------------"
    Add-Report "通过：$SuccessCount"
    Add-Report "警告：$WarningCount"
    Add-Report "失败：$FailCount"
    Add-Report ""

    if ($FailCount) {
        Add-Report '验收未通过。请修复标为 ❌ 的项目，再运行工具箱 2 部署、3 复查。MCP 修复入口为 4 → 2。'
    } elseif ($WarningCount) {
        Add-Report '必需项已通过，仍有警告。请核对可选软件、服务及未完成的在线检查。'
    }
    Add-Report "说明："
    Add-Report "1. 仓库验证、发布保护和插件生成需要 Python 3.9 或更高版本。"
    Add-Report "2. Git 存在本地修改或未固定仓库换行配置时仅记录为警告，不会自动修改或丢弃。"
    Add-Report "3. GitHub 网络、DNS 或代理异常只记录为警告，不会中断环境检查。"
    Add-Report "4. stdio 检查启动依赖，不执行工具。系统默认禁用不计入警告。"
    Add-Report "5. Adobe 软件和脚本目录缺失、可选服务或宿主应用未启动计为警告。宿主应用运行中但发生配置或认证故障计为失败。"
    Add-Report "6. 基础检查核对端口及认证，接入 codex-mcp 后另做初始化与工具列表查询，不调用业务工具。"
    Add-Report "7. 本脚本不会读取或修改 Illustrator 文档。"
    Add-Report "8. 每种运行日志分别保留最近 30 份。"
    Add-Report "9. 本报告不记录密码、Token、API Key、代理地址或代理凭据。"


    # ======================================
    # 保存报告
    #
    # Windows PowerShell 5.1 的 UTF8
    # 会写入 UTF-8 BOM。
    # ======================================

    $Report |
        Set-Content `
            -LiteralPath $LogFile `
            -Encoding UTF8


    # ======================================
    # 输出报告
    # ======================================

    foreach ($Line in $Report) {
        Write-Host $Line
    }

    Write-Host ""
    if ($FailCount) {
        Write-Host "环境验收未通过，失败 $FailCount 项。" -ForegroundColor Red
    } elseif ($WarningCount) {
        Write-Host "必需项通过，警告 $WarningCount 项。" -ForegroundColor Yellow
    } else {
        Write-Host "环境验收通过。" -ForegroundColor Green
    }
    Write-Host "报告文件：$LogFile"
}
catch {
    Write-Host ""
    Write-Host `
        "环境检查失败：$($_.Exception.Message)" `
        -ForegroundColor Red

    exit 1
}

if (-not $NoPause) {
    Write-Host ""
    [void](
        Read-Host "按 Enter 键关闭窗口"
    )
}

if ($FailCount -gt 0) { exit 1 }
exit 0
