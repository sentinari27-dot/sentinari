$cf = "C:\Program Files (x86)\cloudflared\cloudflared.exe"
$root = Split-Path -Parent $PSScriptRoot
$logDir = Join-Path $root "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

$stdoutLog = Join-Path $logDir "demo_tunnel.out.log"
$stderrLog = Join-Path $logDir "demo_tunnel.err.log"
$pidFile = Join-Path $logDir "demo_tunnel.pid"

$proc = Start-Process -FilePath $cf `
  -ArgumentList "tunnel","--url","http://127.0.0.1:8099" `
  -PassThru `
  -RedirectStandardOutput $stdoutLog `
  -RedirectStandardError $stderrLog

$proc.Id | Set-Content -Path $pidFile
Write-Host "Started cloudflared (PID $($proc.Id))."
Write-Host "Wait a few seconds, then check: $stderrLog"
Write-Host "Look for a https://*.trycloudflare.com URL."
