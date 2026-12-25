param(
    [string]$MakeAppx = "",
    [string]$SignTool = "",
    [string]$CertificatePath = "",
    [string]$CertificatePassword = "",
    [switch]$CreateCertificate,
    [string]$InstructionalVideoPath = "",
    [switch]$StageOnly
)

$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
$SentinariRoot = Split-Path -Parent $ProjectRoot
$PackageRoot = Join-Path $ProjectRoot "packaging"
$Stage = Join-Path $ProjectRoot "artifacts\msix-stage"
$Output = Join-Path $ProjectRoot "artifacts\ETDP-APA-Research-Assistant.msix"
$LauncherProject = Join-Path $PackageRoot "launcher\ETDPAPA.Launcher.csproj"
$LauncherOutput = Join-Path $PackageRoot "launcher\bin\Release\net8.0-windows\win-x64\publish\ETDPAPA.exe"
$DocumentationStage = Join-Path $Stage "Documentation"

function Resolve-Tool([string]$Name, [string]$ExplicitPath) {
    if ($ExplicitPath -and (Test-Path -LiteralPath $ExplicitPath)) { return (Resolve-Path -LiteralPath $ExplicitPath).Path }
    $command = Get-Command $Name -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $sdk = Get-ChildItem "C:\Program Files (x86)\Windows Kits\10\bin" -Filter $Name -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($sdk) { return $sdk.FullName }
    throw "$Name was not found. Install the Windows 10/11 SDK or pass its full path."
}

$makeappxPath = $null
$signtoolPath = $null
if (-not $StageOnly) {
    $makeappxPath = Resolve-Tool "makeappx.exe" $MakeAppx
    if ($CertificatePath) { $signtoolPath = Resolve-Tool "signtool.exe" $SignTool }
}

if (-not (Get-Command dotnet.exe -ErrorAction SilentlyContinue)) { throw "dotnet.exe is required to build the MSIX launcher." }
& dotnet.exe publish $LauncherProject -c Release
if ($LASTEXITCODE -ne 0) { throw "The MSIX launcher build failed." }

if (Test-Path -LiteralPath $Stage) { Remove-Item -LiteralPath $Stage -Recurse -Force }
New-Item -ItemType Directory -Path $Stage, (Join-Path $Stage "Assets") -Force | Out-Null

Copy-Item -LiteralPath $LauncherOutput -Destination (Join-Path $Stage "ETDPAPA.exe")
$node = (Get-Command node.exe -ErrorAction SilentlyContinue).Source
if (-not $node) { throw "node.exe was not found. Install Node.js or place node.exe on PATH before packaging." }
Copy-Item -LiteralPath $node -Destination (Join-Path $Stage "node.exe")
Copy-Item -LiteralPath (Join-Path $ProjectRoot "server.js"), (Join-Path $ProjectRoot "manifest.xml"), (Join-Path $ProjectRoot "package.json"), (Join-Path $ProjectRoot "package-lock.json") -Destination $Stage
Copy-Item -LiteralPath (Join-Path $ProjectRoot "web") -Destination $Stage -Recurse
Copy-Item -LiteralPath (Join-Path $ProjectRoot "node_modules") -Destination $Stage -Recurse
Copy-Item -LiteralPath (Join-Path $ProjectRoot "web\assets\icon-80.png") -Destination (Join-Path $Stage "Assets\StoreLogo.png")
Copy-Item -LiteralPath (Join-Path $ProjectRoot "web\assets\icon-80.png") -Destination (Join-Path $Stage "Assets\Square150x150Logo.png")
Copy-Item -LiteralPath (Join-Path $ProjectRoot "web\assets\icon-32.png") -Destination (Join-Path $Stage "Assets\Square44x44Logo.png")
Copy-Item -LiteralPath (Join-Path $PackageRoot "AppxManifest.xml") -Destination $Stage

# Keep the user-facing operating guide and production materials inside the package.
# Only the explicitly named documents are included; the wider Sentinari docs folder
# contains unrelated research files and media that do not belong in this add-in.
New-Item -ItemType Directory -Path $DocumentationStage -Force | Out-Null
$documentationFiles = @(
    @{ Source = Join-Path $SentinariRoot "docs\SENTINARI_OPERATIONAL_MANUAL.md"; Name = "SENTINARI_OPERATIONAL_MANUAL.md" },
    @{ Source = Join-Path $SentinariRoot "docs\SENTINARI_MANUAL_VIDEO_SCRIPT.md"; Name = "SENTINARI_MANUAL_VIDEO_SCRIPT.md" },
    @{ Source = Join-Path $SentinariRoot "docs\SENTINARI_VIDEO_INPUT.txt"; Name = "SENTINARI_VIDEO_INPUT.txt" },
    @{ Source = Join-Path $SentinariRoot "docs\SENTINARI_VIDEO_INPUT.json"; Name = "SENTINARI_VIDEO_INPUT.json" },
    @{ Source = Join-Path $SentinariRoot "docs\SENTINARI_USER_HELP.md"; Name = "SENTINARI_USER_HELP.md" },
    @{ Source = Join-Path $SentinariRoot "docs\SENTINARI_USER_HELP.docx"; Name = "SENTINARI_USER_HELP.docx" },
    @{ Source = Join-Path $SentinariRoot "docs\SENTINARI_USER_HELP.pdf"; Name = "SENTINARI_USER_HELP.pdf" },
    @{ Source = Join-Path $ProjectRoot "DISCLAIMER.md"; Name = "DISCLAIMER.md" },
    @{ Source = Join-Path $ProjectRoot "LICENSE.md"; Name = "LICENSE.md" }
)
foreach ($document in $documentationFiles) {
    if (-not (Test-Path -LiteralPath $document.Source)) {
        throw "Required package document was not found: $($document.Source)"
    }
    Copy-Item -LiteralPath $document.Source -Destination (Join-Path $DocumentationStage $document.Name)
}

# A finished MP4 is optional until the instructional video has been rendered.
# The script accepts an explicit path so the release build cannot accidentally
# package an unrelated research or test clip.
if ($InstructionalVideoPath) {
    if (-not (Test-Path -LiteralPath $InstructionalVideoPath -PathType Leaf)) {
        throw "Instructional video was not found: $InstructionalVideoPath"
    }
    Copy-Item -LiteralPath $InstructionalVideoPath -Destination (Join-Path $DocumentationStage "SENTINARI_OPERATIONAL_GUIDE.mp4")

    $subtitleCandidate = [System.IO.Path]::ChangeExtension($InstructionalVideoPath, ".srt")
    if (Test-Path -LiteralPath $subtitleCandidate -PathType Leaf) {
        Copy-Item -LiteralPath $subtitleCandidate -Destination (Join-Path $DocumentationStage "SENTINARI_OPERATIONAL_GUIDE.srt")
    }
}

if ($StageOnly) {
    Write-Host "MSIX staging completed: $Stage"
    Get-ChildItem -LiteralPath $Stage -Recurse -File | ForEach-Object { Write-Host $_.FullName }
    return
}

if (Test-Path -LiteralPath $Output) { Remove-Item -LiteralPath $Output -Force }
& $makeappxPath pack /d $Stage /p $Output /o
if ($LASTEXITCODE -ne 0) { throw "MSIX creation failed." }

if ($CertificatePath) {
    $args = @("sign", "/fd", "SHA256", "/f", $CertificatePath)
    if ($CertificatePassword) { $args += @("/p", $CertificatePassword) }
    $args += $Output
    & $signtoolPath @args
    if ($LASTEXITCODE -ne 0) { throw "MSIX signing failed." }
}

Write-Host "MSIX created: $Output"
if (-not $CertificatePath) { Write-Warning "Package is unsigned. Pass -CertificatePath to create an installable signed MSIX." }
