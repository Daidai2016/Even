# Unified 7897 switcher v3.1.1. Windows PowerShell 5.1.
param(
    [ValidateSet('v2rayN', 'ClashVerge', 'FlClash', 'ClashParty', 'Stop')]
    [string]$Proxy,
    [string]$V2rayHome = (Join-Path $env:ProgramFiles 'v2rayN-windows-64'),
    [string]$VergeHome = (Join-Path $env:ProgramFiles 'Clash Verge'),
    [string]$FlClashHome = (Join-Path $env:ProgramFiles 'FlClash'),
    [string]$PartyHome = (Join-Path $env:ProgramFiles 'Clash Party')
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'proxy_messages_v1.ps1')
. (Join-Path $PSScriptRoot 'proxy_gui_v1.ps1')
$script:OperationStage = 'Preflight'
$FixedPort = 7897
$RegistryPath = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
$CodexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
$EnvPath = Join-Path $CodexHome '.env'
$VergeData = Join-Path $env:APPDATA 'io.github.clash-verge-rev.clash-verge-rev'
if (-not $Proxy) {
    & (Join-Path $PSScriptRoot 'desktop_proxy_v4.ps1') -KeepEnvironment @PSBoundParameters
    exit $LASTEXITCODE
}
$Mutex = New-Object System.Threading.Mutex($false, 'Local\DevProxySyncSwitch7897')
$Acquired = $false

function Get-ProxySnapshot {
    $key = Get-Item -LiteralPath $RegistryPath
    $present = @($key.GetValueNames())
    $snapshot = [ordered]@{}
    foreach ($name in @('ProxyEnable', 'ProxyServer', 'ProxyOverride', 'AutoConfigURL')) {
        $snapshot[$name] = [ordered]@{ Present = ($present -contains $name); Value = $key.GetValue($name) }
    }
    return ($snapshot | ConvertTo-Json -Depth 4 -Compress)
}
function Test-BytesEqual {
    param([byte[]]$First, [byte[]]$Second)
    if ($null -eq $First -or $null -eq $Second) { return ($null -eq $First -and $null -eq $Second) }
    if ($First.Length -ne $Second.Length) { return $false }
    for ($index = 0; $index -lt $First.Length; $index++) {
        if ($First[$index] -ne $Second[$index]) { return $false }
    }
    return $true
}
function Assert-Unchanged {
    $current = Get-ProxySnapshot
    if ($current -cne $script:BeforeProxy) {
        $before = $script:BeforeProxy | ConvertFrom-Json
        $after = $current | ConvertFrom-Json
        foreach ($field in 'ProxyEnable','ProxyServer','ProxyOverride','AutoConfigURL') {
            if (($before.$field | ConvertTo-Json -Compress) -cne ($after.$field | ConvertTo-Json -Compress)) {
                throw ('System proxy changed: ' + $field)
            }
        }
        throw 'System proxy changed.'
    }
    $current = if (Test-Path -LiteralPath $EnvPath) { [IO.File]::ReadAllBytes($EnvPath) } else { $null }
    if (-not (Test-BytesEqual $script:BeforeEnv $current)) { throw 'Codex .env changed externally. Stopped.' }
}
function Get-Listeners {
    return @(Get-NetTCPConnection -State Listen -LocalPort $FixedPort -ErrorAction SilentlyContinue)
}
function Get-ManagedProcesses {
    $known = @('v2rayN', 'xray', 'sing-box', 'clash-verge', 'verge-mihomo', 'FlClash', 'FlClashCore', 'Clash Party', 'mihomo', 'mihomo-alpha', 'mihomo-smart')
    return @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -in $known })
}
function Get-AllowedPaths {
    return @(
        (Join-Path $V2rayHome 'v2rayN.exe'),
        (Join-Path $V2rayHome 'bin\xray\xray.exe'),
        (Join-Path $V2rayHome 'bin\sing_box\sing-box.exe'),
        (Join-Path $V2rayHome 'bin\sing-box\sing-box.exe'),
        (Join-Path $VergeHome 'clash-verge.exe'),
        (Join-Path $VergeHome 'verge-mihomo.exe'),
        (Join-Path $PartyHome 'Clash Party.exe'),
        (Join-Path $PartyHome 'resources\sidecar\mihomo.exe'),
        (Join-Path $PartyHome 'resources\sidecar\mihomo-alpha.exe'),
        (Join-Path $PartyHome 'resources\sidecar\mihomo-smart.exe'),
        (Join-Path $FlClashHome 'FlClash.exe'),
        (Join-Path $FlClashHome 'FlClashCore.exe'),
        (Join-Path $env:ProgramFiles 'FlClashHelperService\FlClashCore.exe')
    )
}
function Get-ProcessImagePath {
    param($Process)
    try { if ($Process.Path) { return [string]$Process.Path } } catch { }
    try {
        $detail = Get-CimInstance -ClassName Win32_Process -Filter ('ProcessId = ' + [int]$Process.Id) -ErrorAction Stop
        if ($detail -and $detail.ExecutablePath) { return [string]$detail.ExecutablePath }
    } catch { }
    return $null
}
function Test-AllowedProcess {
    param($Process)
    $paths = @(Get-AllowedPaths)
    $path = Get-ProcessImagePath $Process
    if ($path) { return ([IO.Path]::GetFullPath($path) -in $paths) }
    # Service-owned cores (for example Clash Verge service mode runs verge-mihomo as SYSTEM)
    # do not expose their image path to a regular administrator token. Accept only known core
    # names when the matching executable exists at an allowed location.
    $coreNames = @('xray', 'sing-box', 'verge-mihomo', 'mihomo', 'mihomo-alpha', 'mihomo-smart', 'FlClashCore')
    if ($Process.ProcessName -notin $coreNames) { return $false }
    return (@($paths | Where-Object { [IO.Path]::GetFileNameWithoutExtension($_) -ieq $Process.ProcessName -and (Test-Path -LiteralPath $_ -PathType Leaf) }).Count -gt 0)
}
function Assert-ProcessOwnership {
    param($Processes)
    foreach ($item in $Processes) {
        if (-not (Test-AllowedProcess $item)) {
            throw 'Unknown process location; no process stopped. Check install paths or run as administrator.'
        }
    }
    $managedIds = @($Processes | ForEach-Object { $_.Id })
    foreach ($listener in (Get-Listeners)) {
        if ($listener.OwningProcess -notin $managedIds) { throw '7897 belongs to another application; no proxy stopped.' }
    }
}
function Assert-LocalPolicy {
    param([string]$Target)
    if ($Target -eq 'v2rayN') {
        $gui = Get-Content -LiteralPath (Join-Path $V2rayHome 'guiConfigs\guiNConfig.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        if (@($gui.Inbound).Count -ne 1 -or $gui.Inbound[0].LocalPort -ne 7897 -or
            $gui.TunModeItem.EnableTun -or $gui.SystemProxyItem.SysProxyType -ne 2) { throw 'Check v2rayN GUI policy.' }
    }
    if ($Target -eq 'ClashVerge') {
        $prefs = Get-Content -LiteralPath (Join-Path $VergeData 'verge.yaml') -Raw -Encoding UTF8
        if ((Get-VergeGuiText $prefs) -cne $prefs) { throw 'Check Clash Verge GUI policy.' }
    }
    if ($Target -eq 'FlClash') {
        $prefs = Get-Content -LiteralPath (Join-Path $env:APPDATA 'com.follow\clash\shared_preferences.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        $config = $prefs.'flutter.config' | ConvertFrom-Json
        if ($config.networkProps.systemProxy -ne $false -or $config.patchClashConfig.'mixed-port' -ne $FixedPort) {
            throw 'FlClash requires networkProps.systemProxy=false and mixed-port=7897.'
        }
        if ($config.patchClashConfig.tun.enable) { throw 'FlClash TUN is enabled; refusing routing changes.' }
    }
}
function Stop-Managed {
    # GUI termination intentionally bypasses normal-exit Windows proxy cleanup.
    foreach ($name in @('v2rayN', 'clash-verge', 'FlClash', 'Clash Party')) {
        foreach ($item in @(Get-ManagedProcesses | Where-Object ProcessName -eq $name)) {
            if (-not (Test-AllowedProcess $item)) { throw 'Process location changed; stop refused.' }
            Stop-Process -Id $item.Id -ErrorAction Stop
            $item.WaitForExit(3000) | Out-Null
        }
    }
    foreach ($item in @(Get-ManagedProcesses)) {
        if (-not (Test-AllowedProcess $item)) { throw 'Process location changed; stop refused.' }
        Stop-Process -Id $item.Id -ErrorAction Stop
        $item.WaitForExit(5000) | Out-Null
    }
    if (@(Get-ManagedProcesses).Count -or @(Get-Listeners).Count) { throw 'Previous proxy is still running; next proxy not started.' }
    Assert-Unchanged
}
try {
    $Acquired = $Mutex.WaitOne(0)
    if (-not $Acquired) { throw 'Another switch is already running.' }
    $script:BeforeProxy = Get-ProxySnapshot
    $script:BeforeEnv = if (Test-Path -LiteralPath $EnvPath) { [IO.File]::ReadAllBytes($EnvPath) } else { $null }
    $running = @(Get-ManagedProcesses)
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if (@($running | Where-Object ProcessName -eq 'FlClashCore').Count -and -not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'FlClash service-owned Core requires an administrator terminal. Current proxy was not stopped.'
    }
    Assert-ProcessOwnership $running
    if ($Proxy -ne 'Stop') {
        Assert-LocalPolicy $Proxy
        if ($Proxy -eq 'v2rayN') {
            $script:VCoreConfig = Join-Path $V2rayHome 'binConfigs\config.json'
            $core = Get-Content -LiteralPath $script:VCoreConfig -Raw -Encoding UTF8 | ConvertFrom-Json
            $inbounds = @($core.inbounds)
            if (-not $inbounds.Count) { throw 'v2rayN generated Core config has no inbounds.' }
            $isSingBox = @($inbounds | Where-Object { $_.type -eq 'mixed' }).Count -gt 0
            foreach ($inbound in $inbounds) {
                if ($inbound.type -eq 'tun' -or $inbound.set_system_proxy -eq $true) { throw 'Core config requests system routing/proxy control; switch refused.' }
            }
            $mixed = @($inbounds | Where-Object { $_.type -eq 'mixed' -or $_.protocol -eq 'mixed' })
            if ($mixed.Count -ne 1) { throw 'Expected exactly one mixed inbound.' }
            $port = if ($isSingBox) { $mixed[0].listen_port } else { $mixed[0].port }
            if ($port -ne 7897 -or $mixed[0].listen -notin @('127.0.0.1', '::1', 'localhost')) { throw 'v2rayN Core must listen on loopback mixed port 7897.' }
            if ($isSingBox) {
                $script:VCoreExecutable = Join-Path $V2rayHome 'bin\sing_box\sing-box.exe'
                if (-not (Test-Path -LiteralPath $script:VCoreExecutable)) { $script:VCoreExecutable = Join-Path $V2rayHome 'bin\sing-box\sing-box.exe' }
                $script:VCoreArgs = @('run', '-c', ('"' + $script:VCoreConfig + '"'), '-D', ('"' + (Split-Path $script:VCoreConfig) + '"'))
            } else {
                $script:VCoreExecutable = Join-Path $V2rayHome 'bin\xray\xray.exe'
                $script:VCoreArgs = @('run', '-config', ('"' + $script:VCoreConfig + '"'))
            }
            $core = $null; $inbounds = $null; $mixed = $null
        }
        if ($Proxy -eq 'ClashParty') {
            . (Join-Path $PSScriptRoot 'clash_party_v1.ps1')
            $partyData = Join-Path $env:APPDATA 'mihomo-party'
            $partyWork = Join-Path $partyData 'work'
            $partySettings = Get-Content -LiteralPath (Join-Path $partyData 'config.yaml') -Raw -Encoding UTF8
            Assert-PartyProxyMode $partySettings
            if ((Get-PartyGuiText $partySettings) -cne $partySettings) { throw 'Check Clash Party GUI port.' }
            $partyExe = Get-PartyCore $PartyHome $partySettings
            foreach ($file in @('mihomo.yaml','work\config.yaml')) {
                $partyText = Get-Content -LiteralPath (Join-Path $partyData $file) -Raw -Encoding UTF8
                if ((Get-PartyPortText $partyText) -cne $partyText) { throw 'Clash Party requires mixed-port 7897.' }
            }
        }
        $executable = switch ($Proxy) {
            'ClashParty' { Join-Path $PartyHome 'Clash Party.exe' }
            'v2rayN' { Join-Path $V2rayHome 'v2rayN.exe' }
            'FlClash' { Join-Path $FlClashHome 'FlClash.exe' }
            'ClashVerge' { Join-Path $VergeHome 'clash-verge.exe' }
        }
        if (-not (Test-Path -LiteralPath $executable -PathType Leaf)) { throw 'Target executable not found. Supply the installation directory parameter.' }
        if ($Proxy -eq 'ClashVerge') {
            $coreConfig = Join-Path $VergeData 'clash-verge.yaml'
            if (-not (Test-Path -LiteralPath $coreConfig -PathType Leaf)) { throw 'Clash Verge generated Core configuration is missing.' }
            $yaml = Get-Content -LiteralPath $coreConfig -Encoding UTF8
            if (@($yaml | Where-Object { $_ -match '^mixed-port:\s*7897\s*$' }).Count -ne 1) { throw 'Clash Verge Core configuration must use mixed-port 7897.' }
            $inTun = $false
            foreach ($line in $yaml) {
                if ($line -match '^tun:\s*$') { $inTun = $true; continue }
                if ($line -match '^\S') { $inTun = $false }
                if ($inTun -and $line -match '^\s+enable:\s*true\s*$') { throw 'Clash Verge TUN is enabled; switch refused.' }
            }
            $yaml = $null
        }
    }
    Assert-Unchanged
    $script:OperationStage = 'Stop'
    Stop-Managed
    $script:OperationStage = 'Start'
    if ($Proxy -eq 'Stop') { Write-Host 'Core stopped; system proxy and Codex .env unchanged.'; return }
    # Launch the visible client so the tray/UI appears; each client starts its own Core.
    $launchDirectory = switch ($Proxy) {
        'v2rayN' { $V2rayHome }
        'ClashParty' { $PartyHome }
        'ClashVerge' { $VergeHome }
        default { $FlClashHome }
    }
    Start-Process -FilePath $executable -WorkingDirectory $launchDirectory | Out-Null
    $script:OperationStage = 'Wait'
    $ready = $false
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        Start-Sleep -Milliseconds 500
        Assert-Unchanged
        $listeners = @(Get-Listeners)
        if ($listeners.Count) {
            $expectedNames = switch ($Proxy) { 'ClashParty' { [IO.Path]::GetFileNameWithoutExtension($partyExe) }; 'v2rayN' { @('xray', 'sing-box') }; 'ClashVerge' { @('verge-mihomo') }; 'FlClash' { @('FlClashCore') } }
            foreach ($listener in $listeners) {
                $owner = Get-Process -Id $listener.OwningProcess -ErrorAction Stop
                if ($owner.ProcessName -notin $expectedNames -or -not (Test-AllowedProcess $owner)) { throw '7897 listener is not the selected Core.' }
            }
            $ready = $true; break
        }
    }
    if (-not $ready) { throw 'Target Core did not listen on 7897 within 30 seconds.' }
    Write-Host ($Proxy + ' listening on 7897.')
    Assert-Unchanged
    Write-Host 'Switch complete: system proxy and Codex .env unchanged.'
} catch {
    $failureException = $_.Exception
    $reason = $failureException.Message
    $code = switch -Regex ($reason) {
        '^Another switch' { 11; break }
        'administrator|Unknown process location|Process location changed' { 12; break }
        '^7897 belongs to another' { 13; break }
        '^Previous proxy' { 15; break }
        '^Target Core did not listen' { 16; break }
        '^7897 listener' { 17; break }
        '^System proxy changed: ProxyEnable$' { 23; break }
        '^System proxy changed: ProxyServer$' { 24; break }
        '^System proxy changed: ProxyOverride$' { 25; break }
        '^System proxy changed: AutoConfigURL$' { 26; break }
        '^System proxy changed' { 18; break }
        '^Codex .env changed' { 19; break }
        default {
            if ($failureException -is [UnauthorizedAccessException]) { 12 }
            elseif ($script:OperationStage -eq 'Preflight') { 14 }
            else { 20 }
        }
    }
    Write-Error (Get-ProxyFailureMessage $code) -ErrorAction Continue
    exit $code
} finally {
    if ($Acquired) { $Mutex.ReleaseMutex() }
    $Mutex.Dispose()
}
