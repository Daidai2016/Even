# Per-user installation and recovery. Does not launch clients or modify proxy settings.
param([switch]$Restore, [string]$V2rayHome, [string]$VergeHome, [string]$FlClashHome, [string]$PartyHome)
$ErrorActionPreference = 'Stop'
$options = $PSBoundParameters
$restoreLinks = $Restore
. (Join-Path $PSScriptRoot 'proxy_paths_v1.ps1')
. (Join-Path $PSScriptRoot 'guard_proxy_v1.ps1')

function Read-LinkBytes($Path) {
    if ([IO.File]::Exists($Path)) { return ,([IO.File]::ReadAllBytes($Path)) }
}
function Test-SameBytes($Left,$Right) {
    if ($null -eq $Left -or $null -eq $Right) { return ($null -eq $Left -and $null -eq $Right) }
    return [Convert]::ToBase64String($Left) -ceq [Convert]::ToBase64String($Right)
}
function Add-Change($Path,$Data) {
    $before = Read-LinkBytes $Path
    if (Test-SameBytes $before $Data) { return }
    $changes.Add([pscustomobject]@{Path=$Path; Before=$before; After=$Data})
}
function Save-Change($Path,$Data) {
    if ($null -eq $Data) { [IO.File]::Delete($Path); return }
    $temp = $Path + '.' + [guid]::NewGuid().ToString('N') + '.tmp'
    try {
        [IO.File]::WriteAllBytes($temp,$Data)
        if ([IO.File]::Exists($Path)) { [IO.File]::Replace($temp,$Path,[NullString]::Value) }
        else { [IO.File]::Move($temp,$Path) }
    } finally { if ([IO.File]::Exists($temp)) { [IO.File]::Delete($temp) } }
}
function Install-ProxyLinks($Homes,$Root,$Desktop,$Common,[switch]$Undo) {
    $shell = New-Object -ComObject WScript.Shell
    $ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $guard = Join-Path $Root 'Guard.ps1'
    $changes = New-Object 'System.Collections.Generic.List[object]'
    $written = New-Object 'System.Collections.Generic.List[object]'
    $archive = Join-Path $Root ('Archive\' + [guid]::NewGuid().ToString('N'))
    $original = Join-Path $Root 'Original'
    $stage = Join-Path $Root ('Stage-' + [guid]::NewGuid().ToString('N'))
    $snapshots = @{}
    $targets = @()
    $number = 0
    foreach ($app in $apps) {
        $number++
        $name = $app.Label
        $folder = $Homes[$app.Key]
        if (!$folder) { continue }
        $exe = Join-Path $folder $app.Exe
        $local = Join-Path $Desktop "$name.lnk"
        $public = Join-Path $Common "$name.lnk"
        $arg = '-NoProfile -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "' + $guard + '" ' + $number
        $direct = $null
        $managed = $false
        foreach ($path in @($public,$local)) {
            $snapshots[$path] = Read-LinkBytes $path
            if (!(Test-Path -LiteralPath $path)) { continue }
            $link = $shell.CreateShortcut($path)
            if ($path -eq $local -and $link.TargetPath -eq $ps -and $link.Arguments -eq $arg) {
                $managed = $true
            } elseif ($link.TargetPath -eq $exe -and !$link.Arguments) {
                $direct = $path
            } else { throw "同名快捷方式目标或参数不同，已停止：$path" }
        }
        if ($Undo -and !$managed) { continue }
        $targets += [pscustomobject]@{Name=$name; Exe=$exe; Folder=$folder; Local=$local; Public=$public; Direct=$direct; Arg=$arg}
    }
    if (!$targets.Count) { throw '未找到可处理的已安装客户端。' }
    Write-Host ('目标：' + ($targets.Name -join '、'))
    if ($Undo) { Write-Host '恢复个人桌面直启图标，停用这些图标的互斥检查。' }
    else { Write-Host '备份后安装或修复个人桌面互斥图标。同名公共直启图标将移至本机备份，影响其他用户。' }
    Write-Host "备份目录：$Root"
    if (([string](Read-Host '是否继续？（Y/N）')).Trim() -cnotmatch '^[Yy]$') { Write-Host '已取消，未修改快捷方式。'; return }
    [void][IO.Directory]::CreateDirectory($stage)
    try {
        if (!$Undo) {
            [void][IO.Directory]::CreateDirectory($original)
            Add-Change (Join-Path $Root 'homes.json') ([Text.Encoding]::UTF8.GetBytes(($Homes | ConvertTo-Json -Compress)))
            Add-Change $guard (Read-LinkBytes (Join-Path $PSScriptRoot 'guard_proxy_v1.ps1'))
        }
        foreach ($target in $targets) {
            $name = $target.Name
            $backup = Join-Path $original "$name.lnk"
            $file = Join-Path $stage "$name.lnk"
            $new = $shell.CreateShortcut($file)
            $new.TargetPath = $target.Exe
            $new.WorkingDirectory = $target.Folder
            $new.IconLocation = $target.Exe + ',0'
            $new.Save()
            $plain = Read-LinkBytes $file
            if ($target.Direct) { $plain = Read-LinkBytes $target.Direct }
            if ($Undo) {
                if ([IO.File]::Exists($backup)) {
                    $old = $shell.CreateShortcut($backup)
                    if ($old.TargetPath -eq $target.Exe -and !$old.Arguments) { $plain = Read-LinkBytes $backup }
                }
                Add-Change $target.Local $plain
                continue
            }
            if (![IO.File]::Exists($backup)) { Add-Change $backup $plain }
            $new.TargetPath = $ps
            $new.Arguments = $target.Arg
            $new.Description = "$name · 7897 互斥启动"
            $new.WindowStyle = 7
            $new.Save()
            $check = $shell.CreateShortcut($file)
            if ($check.TargetPath -ne $ps -or $check.Arguments -ne $target.Arg) { throw "$name 快捷方式验证失败。" }
            Add-Change $target.Local (Read-LinkBytes $file)
            if ([IO.File]::Exists($target.Public)) { Add-Change $target.Public $null }
        }
        foreach ($path in $snapshots.Keys) {
            if (!(Test-SameBytes $snapshots[$path] (Read-LinkBytes $path))) { throw '桌面快捷方式已变化，请重新检查。' }
        }
        [void][IO.Directory]::CreateDirectory($archive)
        $index = 0
        foreach ($item in $changes) {
            if ($null -ne $item.Before) {
                $copy = Join-Path $archive ("$index-" + [IO.Path]::GetFileName($item.Path))
                [IO.File]::Copy($item.Path,$copy)
                if (!(Test-SameBytes $item.Before (Read-LinkBytes $copy))) { throw '备份核对失败。' }
            }
            $index++
        }
        foreach ($item in $changes) {
            if (!(Test-SameBytes $item.Before (Read-LinkBytes $item.Path))) { throw '目标文件已变化，停止写入。' }
            $written.Add($item)
            Save-Change $item.Path $item.After
            if (!(Test-SameBytes $item.After (Read-LinkBytes $item.Path))) { throw '写入核对失败。' }
        }
        Write-Host '快捷方式处理完成。'
    } catch {
        for ($i=$written.Count-1; $i -ge 0; $i--) {
            $item = $written[$i]
            try {
                $current = Read-LinkBytes $item.Path
                if (Test-SameBytes $current $item.Before) { continue }
                if (!(Test-SameBytes $current $item.After)) { throw '文件已变化' }
                Save-Change $item.Path $item.Before
            } catch { Write-Warning "请手动核对 $($item.Path)，备份位于 $archive" }
        }
        throw
    } finally {
        foreach ($target in $targets) { [IO.File]::Delete((Join-Path $stage ($target.Name+'.lnk'))) }
        [IO.Directory]::Delete($stage)
    }
}
if ($MyInvocation.InvocationName -eq '.') { return }
$mutex = [Threading.Mutex]::new($false,'Local\DevProxySyncSwitch7897')
$locked = $false
try {
    $locked = $mutex.WaitOne(0)
    if (!$locked) { throw '代理切换、初始化或修复正在进行。' }
    $homes = Get-ProxyHomes $options
    Install-ProxyLinks $homes (Join-Path $env:LOCALAPPDATA 'ProxyGuard7897') ([Environment]::GetFolderPath('DesktopDirectory')) ([Environment]::GetFolderPath('CommonDesktopDirectory')) -Undo:$restoreLinks
} finally {
    if ($locked) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
