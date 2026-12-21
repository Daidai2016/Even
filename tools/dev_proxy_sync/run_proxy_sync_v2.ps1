param(
    [ValidateSet('Preview', 'Apply', 'Check', 'Interactive')]
    [string]$Mode = 'Preview',
    [string]$PythonPath
)
$ErrorActionPreference = 'Stop'
# Only inspect the interpreter here; no proxy settings or credentials are read.
$candidates = @()
if ($PythonPath) {
    if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
        throw '指定的 PythonPath 不存在。'
    }
    $candidates += (Resolve-Path -LiteralPath $PythonPath).Path
} else {
    $py = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($py) {
        $resolved = & $py.Source -3 -I -c 'import sys; print(sys.executable)' 2>$null
        if ($LASTEXITCODE -eq 0) { $candidates += [string]$resolved }
    }
    $python = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($python -and $python.Source -notmatch '[\\/]WindowsApps[\\/]') {
        $candidates += $python.Source
    }
}
$probe = 'import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)'
$selected = $null
foreach ($candidate in ($candidates | Select-Object -Unique)) {
    & $candidate -I -c $probe 2>$null
    if ($LASTEXITCODE -eq 0) { $selected = $candidate; break }
}
if (-not $selected) {
    throw '未找到可用 Python。需要 Python 3.9+；可用 -PythonPath 指定本机解释器。'
}
Write-Host 'Python 依赖检查通过。'
if ($Mode -eq 'Check') { exit 0 }
$scriptPath = Join-Path $PSScriptRoot 'sync_v6.py'
if ($Mode -eq 'Interactive') {
    & $selected -I $scriptPath
    exit $LASTEXITCODE
}
$action = if ($Mode -eq 'Apply') { '--apply' } else { '--preview' }
& $selected -I $scriptPath $action
exit $LASTEXITCODE
