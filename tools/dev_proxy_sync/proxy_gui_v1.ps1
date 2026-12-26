# GUI fields are authoritative when clients regenerate their core configuration.
function Set-ProxyYamlScalar {
    param([string]$Text,[string]$Key,[string]$Allowed,[string]$Value)
    $prefix = '(?m)^' + [regex]::Escape($Key) + '[ \t]*:'
    $items = [regex]::Matches($Text,$prefix)
    $field = [regex]::Match($Text,($prefix + '[ \t]*(' + $Allowed + ')[ \t]*(?:#[^\r\n]*)?\r?$'))
    if ($items.Count -ne 1 -or !$field.Success) { throw 'Invalid or duplicate proxy setting.' }
    $token = $field.Groups[1]
    return $Text.Remove($token.Index,$token.Length).Insert($token.Index,$Value)
}

function Get-PartyGuiText {
    param([string]$Text)
    if ($Text -match '(?m)^enableMixedPort:[ \t]*false\b' -or
        $Text -match '(?m)^show(?:Socks|Http|Redir|Tproxy)Port:[ \t]*7897\b') {
        throw 'Disabled or conflicting Clash Party port.'
    }
    return Set-ProxyYamlScalar $Text 'showMixedPort' '\d+' '7897'
}

function Assert-PartyProxyMode {
    param([string]$Text)
    $blocks = [regex]::Matches($Text,'(?m)^sysProxy:[ \t]*(?:#[^\r\n]*)?\r?\n((?:[ \t][^\r\n]*(?:\r?\n|\z)|\r?\n)*)')
    if ([regex]::Matches($Text,'(?m)^sysProxy:').Count -ne 1 -or $blocks.Count -ne 1 -or
        [regex]::Matches($blocks[0].Groups[1].Value,'(?m)^[ \t]+enable:').Count -ne 1 -or
        $blocks[0].Groups[1].Value -notmatch '(?m)^[ \t]+enable:[ \t]*false[ \t]*(?:#[^\r\n]*)?\r?$') {
        throw 'Check Clash Party system proxy mode.'
    }
}

function Get-VergeGuiText {
    param([string]$Text)
    if ($Text -match '(?m)^enable_tun_mode:[ \t]*true\b' -or
        $Text -match '(?m)^verge_(?:port|socks_port|redir_port|tproxy_port):[ \t]*7897\b') {
        throw 'Check Clash Verge TUN and port conflicts.'
    }
    $keys = @('verge_mixed_port','mixed_port' | Where-Object { $Text -match ('(?m)^' + $_ + ':') })
    if (!$keys.Count) { throw 'Unknown Clash Verge mixed port.' }
    foreach ($key in $keys) { $Text = Set-ProxyYamlScalar $Text $key '\d+|null' '7897' }
    foreach ($key in 'enable_system_proxy','enable_proxy_guard') {
        if ($key -eq 'enable_system_proxy' -or $Text -match ('(?m)^' + $key + ':')) {
            $Text = Set-ProxyYamlScalar $Text $key 'true|false|null' 'false'
        }
    }
    return $Text
}
