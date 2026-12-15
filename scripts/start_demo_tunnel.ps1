$root = Split-Path -Parent $PSScriptRoot
$logDir = Join-Path $root "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

$outLog = Join-Path $logDir "demo_tunnel.out.log"
$errLog = Join-Path $logDir "demo_tunnel.err.log"
$pidFile = Join-Path $logDir "demo_tunnel.pid"

# Clear old logs.
"" | Set-Content -Path $outLog
"" | Set-Content -Path $errLog

$proc = Start-Process -FilePath "ssh" `
  -ArgumentList "-o","StrictHostKeyChecking=no","-o","ServerAliveInterval=30","-R","80:127.0.0.1:8099","nokey@localhost.run","--","--inject-http-proxy-headers" `
  -PassThru `
  -RedirectStandardOutput $outLog `
  -RedirectStandardError $errLog

$proc.Id | Set-Content -Path $pidFile
Write-Host "Started SSH tunnel (PID $($proc.Id))."
Write-Host "Waiting for the public URL..."

Start-Sleep -Seconds 15
$allText = (Get-Content $outLog -ErrorAction SilentlyContinue) + (Get-Content $errLog -ErrorAction SilentlyContinue)
$url = [regex]::Match(($allText -join "`n"), "https://[a-z0-9]+\.app\.lhr\.life").Value
if ($url) {
    Write-Host "Public URL: $url"
} else {
    Write-Host "URL not found yet. Check: $errLog"
}
