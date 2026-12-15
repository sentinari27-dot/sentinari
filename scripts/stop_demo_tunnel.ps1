$root = Split-Path -Parent $PSScriptRoot
$pidFile = Join-Path $root "logs\demo_tunnel.pid"

if (Test-Path $pidFile) {
    $tunnelPid = Get-Content $pidFile -ErrorAction SilentlyContinue
    if ($tunnelPid) {
        Stop-Process -Id $tunnelPid -Force -ErrorAction SilentlyContinue
    }
    Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
}

Get-Process -Name "cloudflared" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Write-Host "Demo tunnel stopped."
