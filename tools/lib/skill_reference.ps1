# Skill reference entry point V2.0.0. Windows PowerShell 5.1.
[CmdletBinding()]
param(
    [switch]$Update,
    [ValidateNotNullOrEmpty()][string]$DesktopRoot
)

$ErrorActionPreference = 'Stop'
$tools = Split-Path -Parent $PSScriptRoot
$root = Split-Path -Parent $tools
$page = Join-Path $root 'docs\SKILL_QUICK_REFERENCE_ZH.html'
if ($Update -or !(Test-Path -LiteralPath $page -PathType Leaf)) {
    & python.exe -I -B (Join-Path $PSScriptRoot 'skill_reference.py')
    if ($LASTEXITCODE -ne 0) { throw '速查表更新失败。请检查技能目录和中文映射，原页面未替换。' }
}
if (!(Test-Path -LiteralPath $page -PathType Leaf)) { throw '未生成 Skill 中文速查表。' }

if ($DesktopRoot) {
    $config = Get-Content -LiteralPath (Join-Path $tools 'config\shortcut_config.json') -Encoding UTF8 -Raw | ConvertFrom-Json
    $entries = @($config.shortcuts | Where-Object type -eq 'skill_reference')
    if ($entries.Count -ne 1) { throw '需要唯一的速查表快捷方式配置。' }
    $item = $entries[0]
    foreach ($name in @($config.workspace.name, $item.group, $item.name, $item.icon)) {
        if (!$name -or $name -in @('.','..') -or $name.IndexOfAny([IO.Path]::GetInvalidFileNameChars()) -ge 0) {
            throw '速查表快捷方式路径配置无效。'
        }
    }
    $folder = [IO.Path]::GetFullPath($DesktopRoot)
    foreach ($child in @($config.workspace.name, $item.group)) {
        $folder = Join-Path $folder $child
        if ([IO.Directory]::CreateDirectory($folder).Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw '工作台目录包含重定向，未写入快捷方式。'
        }
    }
    $path = Join-Path $folder ($item.name + '.lnk')
    $shell = New-Object -ComObject WScript.Shell
    $link = $shell.CreateShortcut($path)
    $target = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $arguments = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + $PSCommandPath + '"'
    if (Test-Path -LiteralPath $path) {
        if ($link.TargetPath -eq $target -and $link.Arguments -eq $arguments) { return }
        $legacy = $link.TargetPath -eq $page -and !$link.Arguments
        $managed = [IO.Path]::GetFileName($link.TargetPath) -eq 'powershell.exe' -and $link.Arguments -eq $arguments
        if ($link.Description -ne $item.description -or !($legacy -or $managed)) {
            throw '已保留同名的其他快捷方式，请检查桌面工作台。'
        }
    }
    $link.TargetPath = $target
    $link.Arguments = $arguments
    $link.WorkingDirectory = $root
    $link.Description = $item.description
    $link.IconLocation = (Join-Path $root ('assets\icons\ico\' + $item.icon)) + ',0'
    $link.Save()
    $saved = $shell.CreateShortcut($path)
    if ($saved.TargetPath -ne $target -or $saved.Arguments -ne $arguments) { throw '速查表快捷方式校验失败。' }
    Write-Host "快捷方式已就绪：$path"
} elseif (!$Update) {
    $desk = Join-Path $PSScriptRoot 'skill_desk.py'
    Start-Process -FilePath 'python.exe' -WindowStyle Hidden -ArgumentList ('-I -B "' + $desk + '"')
}
