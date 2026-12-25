# Desktop entry v4.1; Windows PowerShell 5.1 / STA.
param(
    [string]$CodexDirectory = $(if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }),
    [switch]$KeepEnvironment,
    [string]$ExpectedUserProfile = $env:USERPROFILE,
    [string]$V2rayHome = (Join-Path $env:ProgramFiles 'v2rayN-windows-64'),
    [string]$VergeHome = (Join-Path $env:ProgramFiles 'Clash Verge'),
    [string]$FlClashHome = (Join-Path $env:ProgramFiles 'FlClash'),
    [string]$AvailableProxies = 'v2rayN,ClashVerge,FlClash,ClashParty',
    [string]$PartyHome = (Join-Path $env:ProgramFiles 'Clash Party')
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'proxy_messages_v1.ps1')
. (Join-Path $PSScriptRoot 'proxy_state_v1.ps1')
$script:FailureCode = 0
Add-Type -AssemblyName System.Windows.Forms
$mutex = New-Object System.Threading.Mutex($false, 'Local\DevProxySyncDesktop7897')
$acquired = $false

function Update-CodexProxyEnvironment {
    $path = Join-Path $CodexDirectory '.env'
    $expected = [ordered]@{
        HTTP_PROXY = 'http://127.0.0.1:7897'
        HTTPS_PROXY = 'http://127.0.0.1:7897'
        NO_PROXY = 'localhost,127.0.0.1,::1'
    }
    $exists = Test-Path -LiteralPath $path -PathType Leaf
    $bytes = if ($exists) { [IO.File]::ReadAllBytes($path) } else { [byte[]]@() }
    $hasBom = $bytes.Length -ge 3 -and $bytes[0] -eq 239 -and $bytes[1] -eq 187 -and $bytes[2] -eq 191
    $strictUtf8 = New-Object Text.UTF8Encoding($false, $true)
    $text = $strictUtf8.GetString($bytes)
    if ($hasBom) { $text = $text.Substring(1) }
    $newline = if ($text.Contains("`r`n")) { "`r`n" } else { "`n" }
    $seen = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::Ordinal)
    $regex = New-Object Text.RegularExpressions.Regex('(?m)^[ \t]*(?:export[ \t]+)?(HTTP_PROXY|HTTPS_PROXY|NO_PROXY)[ \t]*=[^\r\n]*(?:\r?\n|$)')
    $replace = [Text.RegularExpressions.MatchEvaluator]{
        param($match)
        $key = $match.Groups[1].Value
        if (-not $seen.Add($key)) { return '' }
        $suffix = if ($match.Value.EndsWith("`n")) { $newline } else { '' }
        return $key + '=' + $expected[$key] + $suffix
    }
    $updated = $regex.Replace($text, $replace)
    foreach ($key in $expected.Keys) {
        if (-not $seen.Contains($key)) {
            if ($updated -and -not $updated.EndsWith("`n")) { $updated += $newline }
            $updated += $key + '=' + $expected[$key] + $newline
        }
    }
    if ($updated -ceq $text -and $exists) { return }
    $backup = $null
    if ($exists) {
        $backup = $path + '.before-fixed7897-' + [Guid]::NewGuid().ToString('N') + '.bak'
        [IO.File]::Copy($path, $backup, $false)
        $current = [IO.File]::ReadAllBytes($path)
        if ($current.Length -ne $bytes.Length) { throw 'Environment file changed concurrently.' }
        for ($i = 0; $i -lt $bytes.Length; $i++) {
            if ($current[$i] -ne $bytes[$i]) { throw 'Environment file changed concurrently.' }
        }
    }
    if (-not (Test-Path -LiteralPath $CodexDirectory)) { [IO.Directory]::CreateDirectory($CodexDirectory) | Out-Null }
    $encoding = New-Object Text.UTF8Encoding($hasBom)
    try { [IO.File]::WriteAllText($path, $updated, $encoding) }
    catch {
        if ($backup) { [IO.File]::Copy($backup, $path, $true) }
        throw
    }
    [Windows.Forms.MessageBox]::Show('Codex 代理环境已固定为 7897。请保存工作后重启 Codex；原有环境文件已在同目录备份。', '统一代理 7897') | Out-Null
}

try {
    $acquired = $mutex.WaitOne(0)
    if (-not $acquired) { $script:FailureCode = 11; throw 'Another desktop switch is running.' }
    if ($env:USERPROFILE -ine $ExpectedUserProfile) { $script:FailureCode = 12; throw 'Different Windows account; refusing to modify its settings.' }
    . (Join-Path $PSScriptRoot 'proxy_paths_v1.ps1')
    $homes = Get-ProxyHomes $PSBoundParameters
    $state = $null
    try { $state = Get-ProxyState $PSBoundParameters } catch { }
    $clientReady = @{}
    if ($state) { foreach ($c in $state.Clients) { $clientReady[$c.Name] = [bool]$c.Ready } }
    if ($homes.v2rayN) { $V2rayHome = $homes.v2rayN }
    if ($homes.ClashVerge) { $VergeHome = $homes.ClashVerge }
    if ($homes.ClashParty) { $PartyHome = $homes.ClashParty }
    if ($homes.FlClash) { $FlClashHome = $homes.FlClash }
    $form = New-Object Windows.Forms.Form
    $form.Text = '统一代理 7897'
    $form.Width = 410; $form.Height = 322; $form.StartPosition = 'CenterScreen'
    $form.FormBorderStyle = 'FixedDialog'; $form.MaximizeBox = $false; $form.TopMost = $true
    $label = New-Object Windows.Forms.Label
    $label.Text = if ($state -and -not $state.Ready) {
        "部分客户端配置尚未统一到 7897。`n请先在代理菜单选 1 初始化，再执行切换。"
    } else {
        "选择代理软件，Codex 始终使用 127.0.0.1:7897。`n未就绪或未安装的软件按钮不可用。"
    }
    $label.AutoSize = $true; $label.Left = 16; $label.Top = 16
    $form.Controls.Add($label)
    $position = 48
    foreach ($choice in @('v2rayN', 'ClashVerge', 'FlClash', 'ClashParty', 'Stop')) {
        $button = New-Object Windows.Forms.Button
        $button.Text = switch ($choice) { 'ClashParty' { 'Clash Party' }; 'ClashVerge' { 'Clash Verge' }; 'Stop' { '停止代理内核（保留系统设置）' }; default { $choice } }
        if ($choice -ne 'Stop' -and (!$homes[$choice] -or $choice -notin @($AvailableProxies -split ',') -or ($clientReady.ContainsKey($choice) -and -not $clientReady[$choice]))) { $button.Enabled = $false }
        $button.Tag = $choice; $button.Left = 16; $button.Top = $position; $button.Width = 360; $button.Height = 34
        $button.Add_Click({ $this.FindForm().Tag = $this.Tag; $this.FindForm().Close() })
        $form.Controls.Add($button); $position += 42
    }
    $form.ShowDialog() | Out-Null
    $choice = $form.Tag
    $form.Dispose()
    if (-not $choice) { return }
    if ($choice -ne 'Stop' -and !$KeepEnvironment) {
        $script:FailureCode = 22
        Update-CodexProxyEnvironment
        $script:FailureCode = 0
    }
    $switcher = Join-Path $PSScriptRoot 'switch_proxy_v3.ps1'
    $start = New-Object Diagnostics.ProcessStartInfo
    $start.FileName = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $start.Arguments = '-NoProfile -STA -ExecutionPolicy Bypass -File "' + $switcher + '" -Proxy ' + $choice
    foreach ($item in @(@('V2rayHome', $V2rayHome), @('VergeHome', $VergeHome), @('FlClashHome', $FlClashHome), @('PartyHome', $PartyHome))) {
        if ($item[1].Contains('"')) { throw 'Invalid installation path.' }
        $start.Arguments += ' -' + $item[0] + ' "' + $item[1] + '"'
    }
    $start.WorkingDirectory = $PSScriptRoot
    $start.UseShellExecute = $false; $start.CreateNoWindow = $true
    $start.RedirectStandardOutput = $false; $start.RedirectStandardError = $false
    $start.EnvironmentVariables['CODEX_HOME'] = $CodexDirectory
    $process = New-Object Diagnostics.Process
    $process.StartInfo = $start
    try {
        $script:FailureCode = 20
        $process.Start() | Out-Null
        # No redirected pipes: native Core children can inherit them and prevent EOF forever.
        if (-not $process.WaitForExit(45000)) {
            $script:FailureCode = 21
            try { $process.Kill() } catch { }
            throw 'Proxy switch timed out.'
        }
        if ($process.ExitCode -ne 0) {
            $script:FailureCode = $process.ExitCode
            throw 'Proxy switch failed.'
        }
    } finally { $process.Dispose() }
    $productName = switch ($choice) { 'ClashVerge' { 'Clash Verge' }; 'ClashParty' { 'Clash Party' }; default { $choice } }
    $message = if ($choice -eq 'Stop') { '代理内核已停止。系统代理设置及 Codex 环境保留。' } else { "$productName 已启动并监听 7897。系统代理及 Codex 环境保持不变。" }
    [Windows.Forms.MessageBox]::Show($message, '统一代理 7897') | Out-Null
} catch {
    # Do not display raw parser errors: malformed configuration may contain private data.
    $message = if ($script:FailureCode -eq 22) {
        'Codex 环境文件未能更新，未执行代理切换。请检查配置目录的写入权限及 UTF-8 编码；若已生成备份，可在同目录找到。'
    } else { Get-ProxyFailureMessage $script:FailureCode }
    if ($script:FailureCode -eq 14 -and $state -and $choice) {
        $item = @($state.Clients | Where-Object { $_.Name -eq $choice })[0]
        if ($item -and $item.Installed) {
            $shown = if ($null -eq $item.Port) { '缺失' } else { [string]$item.Port }
            $message += "`r`n`r`n$($item.Name) 当前混合端口：$shown；说明：$($item.Issue)。`r`n请先在代理菜单选 1 初始化，再执行切换。"
        }
    }
    [Windows.Forms.MessageBox]::Show($message, '统一代理 7897', 'OK', 'Warning') | Out-Null
    if (!$script:FailureCode) { $script:FailureCode = 1 }
    exit $script:FailureCode
} finally {
    if ($acquired) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
