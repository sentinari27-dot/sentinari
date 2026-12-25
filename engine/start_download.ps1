# Detached launcher for the weights download (survives this console).
$p = Start-Process -FilePath 'powershell.exe' `
    -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', 'E:\sentinari\engine\fetch_weights.ps1' `
    -WindowStyle Hidden `
    -RedirectStandardOutput 'E:\sentinari\engine\fetch_weights.log' `
    -RedirectStandardError 'E:\sentinari\engine\fetch_weights.err.log' `
    -PassThru
Write-Output ('download PID ' + $p.Id)
