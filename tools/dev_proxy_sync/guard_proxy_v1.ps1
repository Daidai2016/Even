param([ValidateRange(1,4)][int]$ClientId,[switch]$TestOnly, [switch]$Status)
$ErrorActionPreference = 'Stop'
$port = 7897
$apps = @(
    @{Label='v2rayN'; Exe='v2rayN.exe'; Core='xray|sing-box|mihomo(-windows-amd64-v1)?|v2ray'},
    @{Label='FlClash'; Exe='FlClash.exe'; Core='FlClashCore'},
    @{Label='Clash Verge'; Exe='clash-verge.exe'; Core='verge-mihomo(-alpha)?'},
    @{Label='Clash Party'; Exe='Clash Party.exe'; Core='mihomo(-alpha|-smart)?'}
)
foreach ($a in $apps) {
    $a.Gui = [IO.Path]::GetFileNameWithoutExtension($a.Exe)
    $a.Key = $a.Label.Replace(' ','')

}
if ($MyInvocation.InvocationName -eq '.') { return }

function Get-ProxyState {
    $clients = @(Get-Process | Where-Object { $_.ProcessName -in $apps.Gui } |
        Select-Object -ExpandProperty ProcessName -Unique)
    $tcp = @(Get-NetTCPConnection -State Listen | Where-Object LocalPort -eq $port |
        Select-Object -ExpandProperty OwningProcess -Unique)
    $udp = @(Get-NetUDPEndpoint | Where-Object LocalPort -eq $port |
        Select-Object -ExpandProperty OwningProcess -Unique)
    $names = @{}
    foreach ($n in ($tcp + $udp)) {
        $names["$n"] = (Get-Process -Id $n -ErrorAction SilentlyContinue).ProcessName
        if (!$names["$n"]) { $names["$n"] = '未知' }
    }
    [pscustomobject]@{Clients=$clients; TCP=$tcp; UDP=$udp; Names=$names}
}
function Show-ProxyState($state) {
    if ($state.Clients.Count) { Write-Host "运行中的客户端  $($state.Clients -join '、')" }
    else { Write-Host '未检测到这四款客户端的界面进程' }
    foreach ($proto in 'TCP','UDP') {
        if (!$state.$proto.Count) { Write-Host "$proto $port  空闲" }
        foreach ($n in $state.$proto) { Write-Host "$proto $port  $($state.Names["$n"]).exe  PID=$n" }
    }
}
function Test-Ready($state,$app) {
    if ($state.Clients.Count -ne 1 -or $state.Clients[0] -ne $app.Gui -or $state.TCP.Count -ne 1) { return $false }
    $owner = $state.TCP[0]
    if (@($state.UDP | Where-Object { $_ -ne $owner }).Count) { return $false }
    $name = $state.Names["$owner"]
    return ($name -eq $app.Gui -or $name -match ('^(' + $app.Core + ')$'))
}
function Start-Guarded {
    $app = $apps[[int]$ClientId - 1]
    $mutex = [Threading.Mutex]::new($false,'Global\ProxyMenu_7897')
    $switch = [Threading.Mutex]::new($false,'Local\DevProxySyncSwitch7897')
    $switchLocked = $false
    $locked = $false
    try {
        try { $locked = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $locked = $true }
        try { $switchLocked = $switch.WaitOne(0) } catch [Threading.AbandonedMutexException] { $switchLocked = $true }
        if (!$switchLocked) { throw '正在切换或初始化代理，请稍后再试。' }
        if (!$locked) { throw '另一个启动请求正在处理，请稍后检查。' }
        $state = Get-ProxyState
        if ($state.Clients.Count -or $state.TCP.Count -or $state.UDP.Count) {
            $info = @($state.Clients) + @($state.Names.Values) | Sort-Object -Unique
            throw "已拦截 $($app.Label)。当前运行或占用 7897 的程序为 $($info -join '、')。请从托盘退出当前代理后再切换。"
        }
        $homes = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'homes.json') -Encoding UTF8 -Raw | ConvertFrom-Json
        $folder = $homes.($app.Key)
        if (!$folder) { throw '安装位置缺失，请从统一代理菜单选 4 修复。' }
        $executable = Join-Path $folder $app.Exe
        if (!(Test-Path -LiteralPath $executable -PathType Leaf)) { throw "找不到 $($executable)" }
        if ($TestOnly) { Write-Host "允许启动 $($executable)"; return 0 }
        Start-Process -FilePath $executable -WorkingDirectory (Split-Path $executable)
        Write-Host "已请求启动 $($app.Label)，正在检查监听状态..."
        $timer = [Diagnostics.Stopwatch]::StartNew()
        do {
            Start-Sleep -Milliseconds 600
            $state = Get-ProxyState
            if (Test-Ready $state $app) {
                Show-ProxyState $state
                Write-Host '通过，TCP 监听 PID 唯一，进程名匹配。' -ForegroundColor Green
                return 0
            }
        } while ($timer.Elapsed.TotalSeconds -lt 20)
        Show-ProxyState $state
        throw '启动后未通过验证。请检查客户端及端口配置，未强制结束任何进程。'
    } finally {
        if ($switchLocked) { $switch.ReleaseMutex() }
        $switch.Dispose()
        if ($locked) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
    }
}
try {
    if ($Status) {
        $state = Get-ProxyState
        Show-ProxyState $state
        if (!$state.TCP.Count -and !$state.UDP.Count -and !$state.Clients.Count) {
            Write-Host '7897 空闲，代理尚未启动。启动后重新检查。' -ForegroundColor Yellow
            exit 2
        }
        foreach ($app in $apps) {
            if (Test-Ready $state $app) { Write-Host "通过，$($app.Label) 的 TCP 监听 PID 唯一，进程名匹配。"; exit 0 }
        }
        Write-Host '未确认单一客户端与监听进程匹配。仅启动内核时请核对上面的 PID。'
        exit 1
    }
    if (!$ClientId) { throw '缺少客户端编号' }
    $result = Start-Guarded
    exit $result
} catch {
    if ($TestOnly -or $Status) { Write-Output $_.Exception.Message }
    else { [void](New-Object -ComObject WScript.Shell).Popup($_.Exception.Message,12,'代理互斥启动 · 7897',48) }
    exit 1
}
