# Read-only 7897 state inspection v1.0.1. Windows PowerShell 5.1 / UTF-8 BOM.
. (Join-Path $PSScriptRoot 'proxy_paths_v1.ps1')
. (Join-Path $PSScriptRoot 'clash_party_v1.ps1')

. (Join-Path $PSScriptRoot 'proxy_gui_v1.ps1')
function Get-ProxyState {
    param([System.Collections.IDictionary]$Options = @{})
    $homes = @{}
    try { $homes = Get-ProxyHomes $Options } catch { }
    $clients = New-Object 'System.Collections.Generic.List[object]'
    foreach ($name in @('v2rayN','ClashVerge','FlClash','ClashParty')) {
        $installHome = $homes[$name]
        if (-not $installHome) {
            $clients.Add([pscustomobject]@{ Name=$name; Installed=$false; Port=$null; Ready=$false; Issue='未安装' })
            continue
        }
        $port = $null
        $issues = New-Object 'System.Collections.Generic.List[string]'
        switch ($name) {
            'v2rayN' {
                try {
                    $core = Get-Content -LiteralPath (Join-Path $installHome 'binConfigs\config.json') -Raw -Encoding UTF8 | ConvertFrom-Json
                    $mixed = @($core.inbounds | Where-Object { $_.type -eq 'mixed' -or $_.protocol -eq 'mixed' })
                    if ($mixed.Count -eq 1) {
                        $port = if ($mixed[0].type -eq 'mixed') { $mixed[0].listen_port } else { $mixed[0].port }
                    } else { $issues.Add('内核配置缺少唯一 mixed 入站') }
                    if (@($core.inbounds | Where-Object { $_.type -eq 'tun' -or $_.set_system_proxy -eq $true }).Count) { $issues.Add('TUN 或系统代理接管已开启') }
                    $gui = Get-Content -LiteralPath (Join-Path $installHome 'guiConfigs\guiNConfig.json') -Raw -Encoding UTF8 | ConvertFrom-Json
                    if (@($gui.Inbound).Count -ne 1 -or $gui.Inbound[0].LocalPort -ne 7897) { $issues.Add('界面端口未统一') }
                    if ($gui.TunModeItem.EnableTun) { $issues.Add('GUI TUN 已开启') }
                    if ($gui.SystemProxyItem.SysProxyType -ne 2) { $issues.Add('GUI 系统代理模式非不改变') }
                } catch { $issues.Add('本机配置缺失或格式异常') }
            }
            'ClashVerge' {
                try {
                    $data = Join-Path $env:APPDATA 'io.github.clash-verge-rev.clash-verge-rev'
                    $prefs = Get-Content -LiteralPath (Join-Path $data 'verge.yaml') -Raw -Encoding UTF8
                    if ($prefs -match '(?m)^enable_system_proxy:[ \t]*true\b') { $issues.Add('系统代理接管已开启') }
                    if ($prefs -match '(?m)^enable_proxy_guard:[ \t]*true\b') { $issues.Add('代理守护已开启') }
                    $planned = Get-VergeGuiText $prefs
                    if ($prefs -match '(?m)^(?:verge_)?mixed_port:[ \t]*(?!7897\b)(?:\d+|null)') { $issues.Add('界面端口未统一') }
                    if ($planned -cne $prefs -and !$issues.Count) { $issues.Add('界面代理配置需初始化') }
                    $yaml = Get-Content -LiteralPath (Join-Path $data 'clash-verge.yaml') -Encoding UTF8
                    $m = [regex]::Match(($yaml -join "`n"), '(?m)^mixed-port:[ \t]*(\d+)[ \t]*$')
                    if ($m.Success) { $port = [int]$m.Groups[1].Value } else { $issues.Add('缺少 mixed-port') }
                    $inTun = $false
                    foreach ($line in $yaml) {
                        if ($line -match '^tun:\s*$') { $inTun = $true; continue }
                        if ($line -match '^\S') { $inTun = $false }
                        if ($inTun -and $line -match '^\s+enable:\s*true\s*$') { $issues.Add('TUN 已开启') }
                    }
                } catch { $issues.Add('本机配置缺失或格式异常') }
            }
            'FlClash' {
                try {
                    $prefs = Get-Content -LiteralPath (Join-Path $env:APPDATA 'com.follow\clash\shared_preferences.json') -Raw -Encoding UTF8 | ConvertFrom-Json
                    $cfg = $prefs.'flutter.config' | ConvertFrom-Json
                    $port = $cfg.patchClashConfig.'mixed-port'
                    if ($cfg.networkProps.systemProxy -ne $false) { $issues.Add('系统代理接管已开启') }
                    if ($cfg.patchClashConfig.tun.enable) { $issues.Add('TUN 已开启') }
                } catch { $issues.Add('本机配置缺失或格式异常') }
            }
            'ClashParty' {
                try {
                    $data = Join-Path $env:APPDATA 'mihomo-party'
                    $settings = Get-Content -LiteralPath (Join-Path $data 'config.yaml') -Raw -Encoding UTF8
                    try { Assert-PartyProxyMode $settings } catch { $issues.Add('请核对系统代理接管') }
                    if ((Get-PartyGuiText $settings) -cne $settings) { $issues.Add('界面 showMixedPort 未统一到 7897') }
                    $null = Get-PartyCore $installHome $settings
                    foreach ($file in @('mihomo.yaml','work\config.yaml')) {
                        $text = Get-Content -LiteralPath (Join-Path $data $file) -Raw -Encoding UTF8
                        $null = Get-PartyPortText $text
                        $m = [regex]::Match($text, '(?m)^mixed-port:[ \t]*(\d+)')
                        if (-not $m.Success) { $issues.Add("$file 缺少 mixed-port"); continue }
                        $value = [int]$m.Groups[1].Value
                        if ($null -eq $port) { $port = $value } elseif ($port -ne $value) { $issues.Add('两份配置端口不一致') }
                    }
                    if ($settings -match '(?m)^enableMixedPort:\s*false') { $issues.Add('混合端口已禁用') }
                } catch { $issues.Add('本机配置缺失或格式异常') }
            }
        }
        if ($port -ne 7897) {
            $shown = if ($null -eq $port) { '缺失' } else { [string]$port }
            $issues.Add('混合端口 ' + $shown + '（需 7897）')
        }
        $clients.Add([pscustomobject]@{ Name=$name; Installed=$true; Port=$port; Ready=($issues.Count -eq 0); Issue=($issues -join '；') })
    }
    $codexPath = if ($env:CODEX_HOME) { Join-Path $env:CODEX_HOME '.env' } else { Join-Path $env:USERPROFILE '.codex\.env' }
    $codexPort = $null
    try {
        $text = Get-Content -LiteralPath $codexPath -Raw -Encoding UTF8
        $m = [regex]::Match($text, '(?m)^\s*(?:export[ \t]+)?HTTPS_PROXY[ \t]*=[ \t]*http://127\.0\.0\.1:(\d+)')
        if ($m.Success) { $codexPort = [int]$m.Groups[1].Value }
    } catch { }
    $listeners = @(Get-NetTCPConnection -State Listen -LocalPort 7897 -ErrorAction SilentlyContinue)
    $proxyProcesses = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
        $_.ProcessName -in @('v2rayN','xray','sing-box','clash-verge','verge-mihomo','FlClash','FlClashCore','Clash Party','mihomo','mihomo-alpha','mihomo-smart')
    })
    $notReady = @($clients | Where-Object { $_.Installed -and -not $_.Ready })
    $ready = ($notReady.Count -eq 0 -and $codexPort -eq 7897)
    $next = if (-not $ready -and $proxyProcesses.Count) { '保留当前连接，待可断网时退出代理再选 1 初始化' } elseif (-not $ready) { '1 初始化' } elseif ($listeners.Count -eq 0) { '2 启动或切换代理 → 3 检查 7897' } else { '3 检查 7897 → 5 验证两仓库访问' }
    return [pscustomobject]@{
        Clients = $clients.ToArray()
        CodexEnvPort = $codexPort
        CodexEnvReady = ($codexPort -eq 7897)
        ListenerCount = $listeners.Count
        RunningProcessCount = $proxyProcesses.Count
        Ready = $ready
        NextStep = $next
    }
}

function Show-ProxyState {
    param([System.Collections.IDictionary]$Options = @{})
    $state = Get-ProxyState $Options
    $rows = foreach ($c in $state.Clients) {
        [pscustomobject]@{
            客户端 = $c.Name
            状态 = if (-not $c.Installed) { '未安装' } elseif ($c.Ready) { '就绪' } else { '待初始化' }
            混合端口 = if ($null -eq $c.Port) { '-' } else { $c.Port }
            说明 = $c.Issue
        }
    }
    Write-Host ("当前 7897 状态（只读）`n" + ($rows | Format-Table -AutoSize | Out-String)) -ForegroundColor Cyan
    $envText = if ($state.CodexEnvReady) { '7897 已统一' } else { '端口 ' + $(if ($null -eq $state.CodexEnvPort) { '缺失' } else { $state.CodexEnvPort }) + '（需 7897）' }
    Write-Host ("Codex .env: " + $envText + "；7897 监听: " + $state.ListenerCount + "；代理进程: " + $state.RunningProcessCount)
    Write-Host ("建议下一步: " + $state.NextStep) -ForegroundColor $(if ($state.Ready) { 'Green' } else { 'Yellow' })
    return $state
}
