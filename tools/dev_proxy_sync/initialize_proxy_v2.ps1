# New-computer initialization v2.1.2. Windows PowerShell 5.1 / UTF-8 BOM.
# Never starts/stops an application, changes system proxy, or sends network requests.
param(
    [string]$V2rayHome,
    [string]$VergeHome,
    [string]$FlClashHome,
    [string]$CodexDirectory = $(if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }),
    [string]$PartyHome
)
$ErrorActionPreference = 'Stop'
$plans = New-Object 'System.Collections.Generic.List[object]'
$written = New-Object 'System.Collections.Generic.List[object]'
$originals = @{}
$temporaryFiles = New-Object 'System.Collections.Generic.List[string]'
$stamp = [Guid]::NewGuid().ToString('N')
$tempLink = $null
$mutex = New-Object System.Threading.Mutex($false, 'Local\DevProxySyncDesktop7897')
$locked = $false
$switchMutex = New-Object System.Threading.Mutex($false, 'Local\DevProxySyncSwitch7897')
$switchLocked = $false
$stage = '准备'

function Stop-Initialization {
    param([string]$Message)
    $errorObject = New-Object System.InvalidOperationException($Message)
    $errorObject.Data['ProxyInitSafe'] = $true
    throw $errorObject
}
function Write-AtomicFile {
    param([string]$Path,[byte[]]$Data)
    $temporary = $Path + '.init-' + [Guid]::NewGuid().ToString('N') + '.tmp'
    $script:temporaryFiles.Add($temporary)
    $stream = [IO.File]::Open($temporary,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
    try { $stream.Write($Data,0,$Data.Length); $stream.Flush() } finally { $stream.Dispose() }
    if (Test-Path -LiteralPath $Path) { [IO.File]::Replace($temporary,$Path,[NullString]::Value) }
    else { [IO.File]::Move($temporary,$Path) }
}
function Get-SystemProxySnapshot {
    $key = Get-Item 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
    $snapshot = [ordered]@{}
    foreach ($name in @('ProxyEnable','ProxyServer','ProxyOverride','AutoConfigURL')) {
        $snapshot[$name] = @{ Present = ($key.GetValueNames() -contains $name); Value = $key.GetValue($name) }
    }
    return ($snapshot | ConvertTo-Json -Depth 4 -Compress)
}
function Assert-AppsStopped {
    $running = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
        $_.ProcessName -in @('v2rayN','xray','sing-box','clash-verge','verge-mihomo','FlClash','FlClashCore','Clash Party','mihomo','mihomo-alpha','mihomo-smart')
    })
    if ($running.Count) { Stop-Initialization '代理界面或内核仍在运行。初始化不会自动停止它们，请在软件均未运行时重试。' }
}
function Assert-NoReparsePoint {
    param([string]$Path)
    $cursor = [IO.Path]::GetFullPath($Path)
    while ($cursor) {
        if (Test-Path -LiteralPath $cursor) {
            if ((Get-Item -LiteralPath $cursor -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
                Stop-Initialization '配置路径包含链接或重解析目录，请指定普通本地目录。'
            }
        }
        $parent = Split-Path -Parent $cursor
        if ($parent -eq $cursor) { break }
        $cursor = $parent
    }
}
function Read-Original {
    param([string]$Path)
    $Path = [IO.Path]::GetFullPath($Path)
    Assert-NoReparsePoint $Path
    if (-not $script:originals.ContainsKey($Path)) {
        $script:originals[$Path] = if (Test-Path -LiteralPath $Path -PathType Leaf) { [IO.File]::ReadAllBytes($Path) } else { $null }
    }
    return ,$script:originals[$Path]
}
function Equal-Bytes {
    param([byte[]]$A,[byte[]]$B)
    if ($null -eq $A -or $null -eq $B) { return ($null -eq $A -and $null -eq $B) }
    if ($A.Length -ne $B.Length) { return $false }
    for ($i=0; $i -lt $A.Length; $i++) { if ($A[$i] -ne $B[$i]) { return $false } }
    return $true
}
function Read-Text {
    param([string]$Path, [switch]$Required)
    $data = Read-Original $Path
    if ($null -eq $data) {
        if ($Required) { Stop-Initialization '已安装软件缺少本机配置。请先自行完成首次配置及节点导入，再初始化；当前未修改配置。' }
        return ''
    }
    $encoding = New-Object Text.UTF8Encoding($false,$true)
    return $encoding.GetString($data).TrimStart([char]0xFEFF)
}
function Add-TextPlan {
    param([string]$Path,[string]$Text)
    $Path = [IO.Path]::GetFullPath($Path)
    $old = Read-Original $Path
    $bom = $null -ne $old -and $old.Length -ge 3 -and $old[0] -eq 239 -and $old[1] -eq 187 -and $old[2] -eq 191
    $encoding = New-Object Text.UTF8Encoding($false)
    [byte[]]$data = $encoding.GetBytes($Text)
    if ($bom) { $data = [byte[]](239,187,191) + $data }
    if (-not (Equal-Bytes $old $data)) {
        if (@($script:plans | Where-Object Path -eq $Path).Count) { Stop-Initialization '配置计划包含重复目标，停止初始化。' }
        $script:plans.Add([pscustomobject]@{Path=$Path;Original=$old;Data=$data;Backup=$null})
    }
}
function Set-Field {
    param($Object,[string]$Name,$Value)
    if ($Object.PSObject.Properties[$Name]) { $Object.$Name = $Value }
    else { $Object | Add-Member -MemberType NoteProperty -Name $Name -Value $Value }
}
function Add-JsonPlan {
    param([string]$Path,$Object)
    Add-TextPlan $Path (($Object | ConvertTo-Json -Depth 100) + "`n")
}
. (Join-Path $PSScriptRoot 'proxy_paths_v1.ps1')

. (Join-Path $PSScriptRoot 'proxy_gui_v1.ps1')
function Set-YamlPort {
    param([string]$Path,[string]$Key)
    $text = Read-Text $Path -Required
    if ($Key -eq 'mixed-port' -and $text -match '(?m)^(?:port|socks-port|redir-port|tproxy-port):[ \t]*7897[ \t]*(?:#[^\r\n]*)?\r?$') {
        Stop-Initialization '已有独立代理端口占用 7897，请先处理本机配置中的端口冲突。'
    }
    $pattern = '(?m)^' + [regex]::Escape($Key) + ':\s*\d+[ \t]*(?:#[^\r\n]*)?\r?$'
    $matches = [regex]::Matches($text,$pattern)
    if ($matches.Count -gt 1) { Stop-Initialization 'YAML 含重复端口字段，停止初始化。' }
    if ($matches.Count -eq 1) { $text = [regex]::Replace($text,$pattern,($Key + ': 7897')) }
    else { $text = $Key + ': 7897' + "`n" + $text }
    # Do not rewrite user routing rules or launch a TUN-capable config.
    $inTun = $false
    foreach ($line in ($text -split "`n")) {
        if ($line -match '^tun:\s*$') { $inTun=$true; continue }
        if ($line -match '^\S') { $inTun=$false }
        if (($inTun -and $line -match '^\s+enable:\s*true') -or $line -match '^tun:\s*\{.*enable:\s*true') { Stop-Initialization '发现已启用的 TUN 配置，请先确认并关闭后重试。' }
    }
    Add-TextPlan $Path $text
}
function Plan-CodexEnvironment {
    $path = Join-Path $CodexDirectory '.env'
    $text = Read-Text $path
    $values = [ordered]@{HTTP_PROXY='http://127.0.0.1:7897';HTTPS_PROXY='http://127.0.0.1:7897';NO_PROXY='localhost,127.0.0.1,::1'}
    $newline = if ($text.Contains("`r`n")) { "`r`n" } else { "`n" }
    $seen = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::Ordinal)
    $regex = New-Object Text.RegularExpressions.Regex('(?m)^[ \t]*(?:export[ \t]+)?(HTTP_PROXY|HTTPS_PROXY|NO_PROXY)[ \t]*=[^\r\n]*(?:\r?\n|$)')
    $replace = [Text.RegularExpressions.MatchEvaluator]{param($m)
        $key=$m.Groups[1].Value
        if (-not $seen.Add($key)) { return '' }
        $suffix=if($m.Value.EndsWith("`n")){$newline}else{''}
        return $key+'='+$values[$key]+$suffix
    }
    $text=$regex.Replace($text,$replace)
    foreach($key in $values.Keys) {
        if(-not $seen.Contains($key)) {
            if($text -and -not $text.EndsWith("`n")){$text+=$newline}
            $text+=$key+'='+$values[$key]+$newline
        }
    }
    Add-TextPlan $path $text
}

try {
    $locked=$mutex.WaitOne(0)
    if(-not $locked){Stop-Initialization '桌面切换或另一个初始化任务正在运行，请稍后重试。'}
    $switchLocked=$switchMutex.WaitOne(0)
    if(-not $switchLocked){Stop-Initialization '代理切换任务正在运行，请稍后再初始化。'}
    $beforeProxy=Get-SystemProxySnapshot
    $shell=New-Object -ComObject WScript.Shell
    $stage='识别安装路径'
    try { $homes = Get-ProxyHomes $PSBoundParameters }
    catch { Stop-Initialization '请核对软件安装位置，有多个副本时请用 Home 参数指定目录。' }
    $available=@($homes.Keys|Where-Object{$homes[$_]})
    if(-not $available.Count){Stop-Initialization '未识别到四款软件中的任何一款。请先安装，或通过 Home 参数指定便携版目录。'}
    foreach($name in $homes.Keys){if($homes[$name]){Write-Host ($name+'：已识别')}else{Write-Host ($name+'：未安装，跳过')}}
    Assert-AppsStopped
    if(@(Get-NetTCPConnection -State Listen -LocalPort 7897 -ErrorAction SilentlyContinue).Count){Stop-Initialization '7897 被其他程序占用，请先处理端口冲突。'}
    $stage='准备本机配置'
    if($homes.v2rayN) {
        $guiPath=Join-Path $homes.v2rayN 'guiConfigs\guiNConfig.json'
        $gui=(Read-Text $guiPath -Required)|ConvertFrom-Json
        if(@($gui.Inbound).Count -ne 1 -or -not $gui.SystemProxyItem){Stop-Initialization 'v2rayN 配置结构不受支持，未修改。'}
        Set-Field $gui.Inbound[0] 'LocalPort' 7897
        Set-Field $gui.SystemProxyItem 'SysProxyType' 2
        if($gui.TunModeItem.EnableTun){Stop-Initialization 'v2rayN TUN 已开启，请先确认并关闭后初始化。'}
        Add-JsonPlan $guiPath $gui
        $corePath=Join-Path $homes.v2rayN 'binConfigs\config.json'
        $core=(Read-Text $corePath -Required)|ConvertFrom-Json
        $mixed=@($core.inbounds|Where-Object{$_.type -eq 'mixed' -or $_.protocol -eq 'mixed'})
        if($mixed.Count -ne 1 -or @($core.inbounds|Where-Object{$_.type -eq 'tun'}).Count){Stop-Initialization 'v2rayN 内核配置须包含一个 mixed 入站且无 TUN 入站。'}
        Set-Field $mixed[0] 'listen' '127.0.0.1'
        if($mixed[0].type -eq 'mixed') { Set-Field $mixed[0] 'listen_port' 7897 }
        else { Set-Field $mixed[0] 'port' 7897 }
        foreach($inbound in @($core.inbounds)){if($inbound.PSObject.Properties['set_system_proxy']){Set-Field $inbound 'set_system_proxy' $false}}
        if(@($core.inbounds | Where-Object {$_.port -eq 7897 -or $_.listen_port -eq 7897}).Count -gt 1){Stop-Initialization 'v2rayN 有多个入站使用 7897，请先处理端口冲突。'}
        $coreExe=if($mixed[0].type -eq 'mixed'){Join-Path $homes.v2rayN 'bin\sing_box\sing-box.exe'}else{Join-Path $homes.v2rayN 'bin\xray\xray.exe'}
        if($mixed[0].type -eq 'mixed' -and -not (Test-Path -LiteralPath $coreExe)){$coreExe=Join-Path $homes.v2rayN 'bin\sing-box\sing-box.exe'}
        if(-not (Test-Path -LiteralPath $coreExe -PathType Leaf)){Stop-Initialization 'v2rayN 对应内核未安装完整，请先准备本机内核。'}
        Add-JsonPlan $corePath $core
    }
    if($homes.ClashVerge) {
        if(-not (Test-Path -LiteralPath (Join-Path $homes.ClashVerge 'verge-mihomo.exe') -PathType Leaf)){Stop-Initialization 'Clash Verge 内核未安装完整。'}
        $data=Join-Path $env:APPDATA 'io.github.clash-verge-rev.clash-verge-rev'
        $vergePath=Join-Path $data 'verge.yaml'
        try { Add-TextPlan $vergePath (Get-VergeGuiText (Read-Text $vergePath -Required)) }
        catch { Stop-Initialization '请检查 Clash Verge 界面端口、TUN 和系统代理配置，未写入。' }
        Set-YamlPort (Join-Path $data 'clash-verge.yaml') 'mixed-port'
        if(Test-Path -LiteralPath (Join-Path $data 'config.yaml')){Set-YamlPort (Join-Path $data 'config.yaml') 'mixed-port'}
    }
    if($homes.FlClash) {
        $data=Join-Path $env:APPDATA 'com.follow\clash'
        $prefsPath=Join-Path $data 'shared_preferences.json'
        $prefs=(Read-Text $prefsPath -Required)|ConvertFrom-Json
        $config=$prefs.'flutter.config'|ConvertFrom-Json
        if(-not $config.networkProps -or -not $config.patchClashConfig){Stop-Initialization 'FlClash 本机配置结构不受支持。'}
        if($config.patchClashConfig.tun.enable){Stop-Initialization 'FlClash TUN 已开启，请先确认并关闭后初始化。'}
        Set-Field $config.patchClashConfig 'mixed-port' 7897
        Set-Field $config.networkProps 'systemProxy' $false
        $key=Get-Item 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
        $bypass=[string]$key.GetValue('ProxyOverride','')
        Set-Field $config.networkProps 'bypassDomain' @($bypass.Split(';')|Where-Object{$_})
        $prefs.'flutter.config'=$config|ConvertTo-Json -Depth 100 -Compress
        Add-JsonPlan $prefsPath $prefs
        if(Test-Path -LiteralPath (Join-Path $data 'config.yaml')){Set-YamlPort (Join-Path $data 'config.yaml') 'mixed-port'}
    }
    if($homes.ClashParty) {
        . (Join-Path $PSScriptRoot 'clash_party_v1.ps1')
        $data=Join-Path $env:APPDATA 'mihomo-party'
        try {
            $settings=Read-Text (Join-Path $data 'config.yaml') -Required
            Assert-PartyProxyMode $settings
            Add-TextPlan (Join-Path $data 'config.yaml') (Get-PartyGuiText $settings)
            $null=Get-PartyCore $homes.ClashParty $settings
            foreach($file in @('mihomo.yaml','work\config.yaml')) {
                $path=Join-Path $data $file
                Add-TextPlan $path (Get-PartyPortText (Read-Text $path -Required))
            }
        } catch {
            Stop-Initialization 'Clash Party 本机配置结构不受支持。请检查内核、首次生成的配置、混合端口、系统代理接管和 TUN 开关。'
        }
    }
    Plan-CodexEnvironment
    $launcher=Join-Path $PSScriptRoot 'desktop_proxy_v4.ps1'
    foreach($dependency in @('desktop_proxy_v4.ps1','switch_proxy_v3.ps1','clash_party_v1.ps1','proxy_messages_v1.ps1')) {
        if(-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot $dependency) -PathType Leaf)){Stop-Initialization '仓库缺少桌面入口依赖脚本，请完整拉取仓库。'}
    }
    $desktop=$shell.SpecialFolders.Item('Desktop')
    $linkPath=Join-Path $desktop '统一代理 7897.lnk'
    $oldLink=Read-Original $linkPath
    $linkPlan=[pscustomobject]@{Path=$linkPath;Original=$oldLink;Data=$null;Backup=$null}
    $plans.Add($linkPlan)
    Assert-AppsStopped
    if((Get-SystemProxySnapshot) -cne $beforeProxy){Stop-Initialization '系统代理在准备期间被其他程序改变，停止初始化。'}
    $stage='备份'
    # All existing targets are backed up before any target is modified.
    foreach($plan in $plans) {
        Assert-AppsStopped
        $current=if(Test-Path -LiteralPath $plan.Path){[IO.File]::ReadAllBytes($plan.Path)}else{$null}
        if(-not (Equal-Bytes $plan.Original $current)){Stop-Initialization '配置在准备期间发生变化，未写入配置。'}
        if($null -ne $plan.Original){
            $plan.Backup=$plan.Path+'.before-init7897-'+$stamp+'.bak'
            [IO.File]::Copy($plan.Path,$plan.Backup,$false)
            if(-not (Equal-Bytes $plan.Original ([IO.File]::ReadAllBytes($plan.Backup)))){Stop-Initialization '备份核对失败，未写入配置。'}
        }
    }
    $stage='写入'
    Assert-AppsStopped
    foreach($plan in $plans) {
        Assert-AppsStopped
        $current=if(Test-Path -LiteralPath $plan.Path){[IO.File]::ReadAllBytes($plan.Path)}else{$null}
        if(-not (Equal-Bytes $plan.Original $current)){Stop-Initialization '配置被外部修改，已停止写入。'}
        if($plan -eq $linkPlan) {
            $tempLink=Join-Path $desktop ('proxy-init-'+$stamp+'.lnk')
            $link=$shell.CreateShortcut($tempLink)
            $link.TargetPath=Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
            $arguments='-NoProfile -STA -ExecutionPolicy Bypass -File "'+$launcher+'" -CodexDirectory "'+$CodexDirectory+'" -ExpectedUserProfile "'+$env:USERPROFILE+'" -AvailableProxies "'+($available -join ',')+'"'
            foreach($pair in @(@('V2rayHome','v2rayN'),@('VergeHome','ClashVerge'),@('FlClashHome','FlClash'),@('PartyHome','ClashParty'))){
                if($homes[$pair[1]]){$arguments+=' -'+$pair[0]+' "'+$homes[$pair[1]]+'"'}
            }
            $link.Arguments=$arguments;$link.WorkingDirectory=$PSScriptRoot;$link.WindowStyle=7
            $link.Description='统一 7897 本机代理切换；不进行外网连通性测试。'
            $link.IconLocation=(Join-Path $env:WINDIR 'System32\shell32.dll')+',18'
            $link.Save()
            $plan.Data=[IO.File]::ReadAllBytes($tempLink)
            if($plan.Data.Length -lt 76 -or [BitConverter]::ToUInt32($plan.Data,0) -ne 76){Stop-Initialization '快捷方式格式异常。'}
            $plan.Data[21]=$plan.Data[21] -bor 0x20
        }
        $parent=Split-Path $plan.Path
        if(-not (Test-Path -LiteralPath $parent)){[IO.Directory]::CreateDirectory($parent)|Out-Null}
        $written.Add($plan)
        Write-AtomicFile $plan.Path $plan.Data
        if(-not (Equal-Bytes $plan.Data ([IO.File]::ReadAllBytes($plan.Path)))){Stop-Initialization '文件写入核对失败。'}
        if((Get-SystemProxySnapshot) -cne $beforeProxy){Stop-Initialization '系统代理被外部程序改变，已停止初始化。'}
    }
    Write-Host '初始化完成：已配置本机 7897 端口、Codex .env 和桌面快捷方式。'
    Write-Host '已有文件的备份在各自原目录，后缀为 .before-init7897-*.bak。'
    Write-Host '未启动、停止或切换代理；未修改系统代理；未进行网络测试。'
    Write-Host '如 Codex .env 发生更新，请保存工作并重启 Codex。'
} catch {
    $safeReason=$_.Exception.Message
    $isSafeReason=$_.Exception.Data['ProxyInitSafe'] -eq $true
    $rollbackIncomplete=$false
    for($i=$written.Count-1;$i -ge 0;$i--) {
        $plan=$written[$i]
        try {
            $current=if(Test-Path -LiteralPath $plan.Path){[IO.File]::ReadAllBytes($plan.Path)}else{$null}
            if(Equal-Bytes $plan.Original $current){continue}
            if(-not (Equal-Bytes $plan.Data $current)){$rollbackIncomplete=$true;continue}
            if($null -ne $plan.Original){Write-AtomicFile $plan.Path $plan.Original}
            else{Remove-Item -LiteralPath $plan.Path -ErrorAction Stop}
        } catch {$rollbackIncomplete=$true}
    }
    Write-Host ('初始化未完成，阶段：'+$stage) -ForegroundColor Red
    # Only show our fixed Chinese diagnostics, never raw JSON/parser exceptions.
    if($isSafeReason){Write-Host $safeReason}
    else{Write-Host '请检查软件是否完成首次配置、文件是否为 UTF-8，以及是否有本机配置目录写入权限。'}
    if($rollbackIncomplete){Write-Host '部分文件存在并发修改或无法恢复，请使用原目录备份人工核对。'}
    elseif($written.Count){Write-Host '本次配置写入已回滚，备份保留。'}
    exit 1
} finally {
    if($tempLink -and (Test-Path -LiteralPath $tempLink)){Remove-Item -LiteralPath $tempLink -ErrorAction SilentlyContinue}
    foreach($temporary in $temporaryFiles){if(Test-Path -LiteralPath $temporary){Remove-Item -LiteralPath $temporary -ErrorAction SilentlyContinue}}
    if($switchLocked){$switchMutex.ReleaseMutex()}
    $switchMutex.Dispose()
    if($locked){$mutex.ReleaseMutex()}
    $mutex.Dispose()
}
