# Detached launcher for the download watcher (survives this console).
$p = Start-Process -FilePath 'powershell.exe' `
    -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', 'E:\sentinari\engine\watch_download.ps1' `
    -WindowStyle Hidden `
    -RedirectStandardOutput 'E:\sentinari\engine\watch_download.log' `
    -RedirectStandardError 'E:\sentinari\engine\watch_download.err.log' `
    -PassThru
Write-Output ('watcher PID ' + $p.Id)
