# Clash Party generated YAML only. No process or filesystem writes.
function Get-PartyCore {
    param([string]$PartyHome,[string]$Settings)
    $cores = [regex]::Matches($Settings,'(?m)^core:[ \t]*(mihomo(?:-alpha|-smart)?)[ \t]*\r?$')
    if ($cores.Count -ne 1 -or $Settings -match '(?m)^enableMixedPort:\s*false') {
        throw 'Unsupported Clash Party core or disabled mixed port.'
    }
    $name = $cores[0].Groups[1].Value
    if ($Settings -match '(?m)^enableSmartCore:\s*true') { $name = 'mihomo-smart' }
    $path = Join-Path $PartyHome ('resources\sidecar\' + $name + '.exe')
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw 'Missing Clash Party core.' }
    return $path
}

function Get-PartyPortText {
    param([string]$Text)
    # Only replace the numeric scalar. Preserve comments, indentation and line endings.
    $ports = [regex]::Matches($Text,'(?m)^mixed-port:[ \t]*(\d+)[ \t]*(?:#[^\r\n]*)?\r?$')
    if ($ports.Count -ne 1 -or [regex]::Matches($Text,'(?m)^mixed-port:').Count -ne 1 -or
        $Text -match '(?m)^(?:port|socks-port|redir-port|tproxy-port):[ \t]*7897\b') {
        throw 'Unsupported or conflicting Clash Party port.'
    }
    $inTun = $false
    foreach ($line in ($Text -split '\r?\n')) {
        if ($line -match '^tun:') {
            if ($line -notmatch '^tun:\s*(?:#.*)?$') { throw 'Unsupported Clash Party TUN format.' }
            $inTun = $true
        } elseif ($line -match '^[^\s#]') { $inTun = $false }
        elseif ($inTun -and $line -match '^\s+enable:' -and $line -notmatch '^\s+enable:\s*false\s*(?:#.*)?$') {
            throw 'Clash Party TUN must be disabled.'
        }
    }
    $number = $ports[0].Groups[1]
    return $Text.Remove($number.Index,$number.Length).Insert($number.Index,'7897')
}
