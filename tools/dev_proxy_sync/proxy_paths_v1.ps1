# Shared read-only client discovery v1.0
function Find-Home {
    param([string]$Name,[string]$Executable,[string]$Override)
    $found = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
    $candidates = New-Object 'System.Collections.Generic.List[string]'
    if ($Override) {
        if (-not (Test-Path -LiteralPath (Join-Path $Override $Executable) -PathType Leaf)) { throw ($Name + ' 指定安装目录无效。') }
        return [IO.Path]::GetFullPath($Override).TrimEnd('\')
    }
    foreach ($parent in @($env:ProgramFiles,${env:ProgramFiles(x86)},(Join-Path $env:LOCALAPPDATA 'Programs'),$env:LOCALAPPDATA)) {
        if (-not $parent) { continue }
        foreach ($folder in @($Name,'v2rayN','v2rayN-windows-64','Clash Verge','FlClash')) { $candidates.Add((Join-Path $parent $folder)) }
    }
    $processName = [IO.Path]::GetFileNameWithoutExtension($Executable)
    foreach ($process in @(Get-Process -Name $processName -ErrorAction SilentlyContinue)) {
        $processPath = $null
        try { $processPath = $process.Path } catch { }
        if ($processPath) { $candidates.Add((Split-Path $processPath)) }
    }
    foreach ($command in @(Get-Command $Executable -CommandType Application -ErrorAction SilentlyContinue)) { $candidates.Add((Split-Path $command.Source)) }
    foreach ($root in @('HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall','HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall','HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall')) {
        foreach ($entry in @(Get-ChildItem -LiteralPath $root -ErrorAction SilentlyContinue)) {
            $record = Get-ItemProperty -LiteralPath $entry.PSPath -ErrorAction SilentlyContinue
            if ($record.DisplayName -and $record.DisplayName -match [regex]::Escape($Name)) {
                if ($record.InstallLocation) { $candidates.Add([string]$record.InstallLocation) }
                if ($record.DisplayIcon -match '^"?(.+?\.exe)"?(?:,\d+)?$') { $candidates.Add((Split-Path $Matches[1])) }
            }
        }
    }
    foreach ($hive in @('HKCU:','HKLM:')) {
        $appPath = Join-Path $hive ('Software\Microsoft\Windows\CurrentVersion\App Paths\' + $Executable)
        if (Test-Path -LiteralPath $appPath) {
            $exePath = (Get-Item -LiteralPath $appPath).GetValue('')
            if ($exePath) { $candidates.Add((Split-Path ([string]$exePath).Trim('"'))) }
        }
    }
    foreach ($base in @($shell.SpecialFolders.Item('Desktop'),$shell.SpecialFolders.Item('Programs'),$shell.SpecialFolders.Item('AllUsersPrograms'))) {
        if (-not $base) { continue }
        foreach ($shortcut in @(Get-ChildItem -LiteralPath $base -Filter '*.lnk' -Recurse -File -ErrorAction SilentlyContinue | Where-Object BaseName -Match ([regex]::Escape($Name)))) {
            $target = $shell.CreateShortcut($shortcut.FullName).TargetPath
            if ([IO.Path]::GetFileName($target) -ieq $Executable) { $candidates.Add((Split-Path $target)) }
        }
    }
    foreach ($candidate in $candidates) {
        $candidate = ([string]$candidate).Trim().Trim('"')
        if ($candidate -notmatch '^[A-Za-z]:\\' -or ![IO.Directory]::Exists($candidate)) { continue }
        if ($candidate -and (Test-Path -LiteralPath (Join-Path $candidate $Executable) -PathType Leaf)) {
            [void]$found.Add([IO.Path]::GetFullPath($candidate).TrimEnd('\'))
        }
    }
    if ($found.Count -gt 1) { throw ($Name + ' 找到多个安装副本，请通过对应 Home 参数明确选择。') }
    if ($found.Count -eq 1) { return @($found)[0] }
    return $null
}
function Get-ProxyHomes {
    param([System.Collections.IDictionary]$Options)
    $shell = New-Object -ComObject WScript.Shell
    $link = Join-Path $shell.SpecialFolders.Item('Desktop') '统一代理 7897.lnk'
    $saved = ''
    if (Test-Path -LiteralPath $link -PathType Leaf) {
        $argsText = $shell.CreateShortcut($link).Arguments
        $launcher = Join-Path $PSScriptRoot 'desktop_proxy_v4.ps1'
        if ($argsText -match ('-File\s+"' + [regex]::Escape($launcher) + '"')) { $saved = $argsText }
    }
    $homes = [ordered]@{}
    foreach ($client in @(
        @('v2rayN','v2rayN','v2rayN.exe','V2rayHome'),
        @('ClashVerge','Clash Verge','clash-verge.exe','VergeHome'),
        @('ClashParty','Clash Party','Clash Party.exe','PartyHome'),
        @('FlClash','FlClash','FlClash.exe','FlClashHome')
    )) {
        $override = $Options[$client[3]]
        if (!$override -and $saved -match ('\s-' + $client[3] + '\s+"([A-Za-z]:\\[^"]+)"')) {
            $folder = $Matches[1]
            if (Test-Path -LiteralPath (Join-Path $folder $client[2]) -PathType Leaf) { $override = $folder }
        }
        $homes[$client[0]] = Find-Home $client[1] $client[2] $override
    }
    return $homes
}
