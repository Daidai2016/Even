# Shared navigation helper for Codex Design toolbox menus. Windows PowerShell 5.1.
$script:ToolboxParentCode = 10

function Read-ToolboxChoice {
    param([string]$Prompt)
    $value = Read-Host $Prompt
    if ($null -eq $value) { return $null }
    return ([string]$value).Trim()
}

function Invoke-ToolboxPowerShellFile {
    param(
        [string]$ScriptPath,
        [string[]]$Arguments = @(),
        [switch]$Sta
    )
    $line = '-NoProfile -ExecutionPolicy Bypass'
    if ($Sta) { $line += ' -STA' }
    $line += ' -File "' + $ScriptPath.Replace('"', '\"') + '"'
    foreach ($item in $Arguments) {
        $line += ' "' + ([string]$item).Replace('"', '\"') + '"'
    }
    $process = Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -ArgumentList $line -NoNewWindow -Wait -PassThru
    return [int]$process.ExitCode
}

function Show-ToolboxAfterTask {
    param([int]$Code = 0)
    Write-Host ''
    if ($Code -eq 0) {
        Write-Host '任务执行完毕。' -ForegroundColor Green
    } else {
        Write-Host "任务已结束（退出码 $Code）。" -ForegroundColor Yellow
    }
    Write-Host '1  关闭终端窗口    2  返回上一级菜单'
    while ($true) {
        $choice = Read-ToolboxChoice '请选择（回车返回上一级菜单）'
        if ($null -eq $choice) { return $false }
        if ($choice -eq '' -or $choice -eq '2') { return $true }
        if ($choice -eq '1') { return $false }
        Write-Host '请输入 1 或 2。' -ForegroundColor Yellow
    }
}
