# Codex Design 运行日志 V1.1.0
[CmdletBinding()]
param(
    [ValidateRange(1,1000)][int]$Keep = 30,
    [switch]$Quiet,
    [switch]$PathOnly,
    [switch]$PassThru
)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$local = $env:CODEX_DESIGN_LOCAL
if (!$local) { $local = [Environment]::GetEnvironmentVariable('CODEX_DESIGN_LOCAL','User') }
if (!$local) { $local = Join-Path (Split-Path $repo -Parent) 'Codex_Design_Local' }
if ($local -notmatch '^[A-Za-z]:[\\/]') { throw '本地资源库须使用本机绝对路径。' }
$base = [IO.Path]::GetFullPath($local).TrimEnd('\') + '\'
$root = $repo.TrimEnd('\') + '\'
if ($base.StartsWith($root,'OrdinalIgnoreCase') -or $root.StartsWith($base,'OrdinalIgnoreCase')) {
    throw '本地资源库与仓库不能互相包含。'
}
$logs = Join-Path $base '日志'
for ($dir = [IO.DirectoryInfo]$logs; $dir; $dir = $dir.Parent) {
    if ($dir.Exists -and ($dir.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw '日志路径不能经过链接。' }
}
if ($PathOnly) { return $logs }
$details = @()
$warnings = @()
$removed = 0
if (Test-Path -LiteralPath $logs -PathType Container) {
    foreach ($prefix in @('environment_check','bootstrap_workspace')) {
        $files = @(Get-ChildItem -LiteralPath $logs -File -Filter "$prefix*.txt" | Where-Object {
            $_.Name -cmatch ('^' + $prefix + '_[0-9]{8}_[0-9]{6}\.txt$') -and
            !($_.Attributes -band [IO.FileAttributes]::ReparsePoint)
        } | Sort-Object Name -Descending)
        foreach ($file in ($files | Select-Object -Skip $Keep)) {
            if ($file.DirectoryName -ne $logs) { throw '拒绝清理目录外的文件。' }
            try {
                Remove-Item -LiteralPath $file.FullName -ErrorAction Stop
                $removed++
            } catch { $warnings += "未能清理 $($file.Name)" }
        }
        $details += "$prefix 共 $($files.Count) 份，保留最近 $Keep 份。"
    }
}
if ($PassThru) {
    return [pscustomobject]@{TotalRemoved=$removed; Details=$details; Warnings=$warnings}
}
if (!$Quiet) { Write-Host "日志目录 $logs，已清理 $removed 份。" }
foreach ($message in $warnings) { Write-Warning $message }
