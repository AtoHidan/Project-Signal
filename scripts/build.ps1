param([switch]$Clean)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
$signalPython = Join-Path $PWD '.venv\Scripts\python.exe'
$signalRuntimeFolder = Join-Path $PWD 'runtimes\whisper-vulkan'
if (-not (Test-Path -LiteralPath (Join-Path $signalRuntimeFolder 'whisper-cli.exe'))) { $signalRuntimeFolder = Join-Path $env:LOCALAPPDATA 'SIGNAL\models\whisper-vulkan' }
if (-not (Test-Path -LiteralPath (Join-Path $signalRuntimeFolder 'verified.json'))) { throw 'Verified Whisper Vulkan runtime is required for packaging.' }
$signalRuntimeData = $signalRuntimeFolder + ';runtimes/whisper-vulkan'
$signalAssetsData = (Join-Path $PWD 'signal_studio\assets') + ';signal_studio/assets'
$signalIcon = Join-Path $PWD 'signal_studio\assets\signal.ico'
& $signalPython -c "import PyInstaller; assert PyInstaller.__version__ == '6.22.3'"
if ($LASTEXITCODE -ne 0) { throw 'Use the existing verified PyInstaller 6.22.3 development environment.' }
& $signalPython scripts/make_icon.py
if ($LASTEXITCODE -ne 0) { throw 'Application icon generation failed.' }
$Version = 'v0.6'
$cleanArgs = if ($Clean) { @('--clean') } else { @() }
& $signalPython -m PyInstaller --noconfirm @cleanArgs --onedir --windowed --name SIGNAL --icon $signalIcon --distpath "dist/$Version" --workpath "build/$Version" --specpath "build/$Version" --collect-data faster_whisper --collect-data imageio_ffmpeg --collect-data rapidocr_onnxruntime --collect-binaries ctranslate2 --add-data $signalRuntimeData --add-data $signalAssetsData --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets --exclude-module PySide6.QtWebEngineQuick --exclude-module PySide6.QtPdf --exclude-module PySide6.QtPdfWidgets --exclude-module pytest --exclude-module tkinter launch.py
if ($LASTEXITCODE -ne 0) { throw 'Portable build failed.' }
$output = "dist/$Version/SIGNAL"
Copy-Item -LiteralPath README.md, THIRD_PARTY.md, LICENSE -Destination $output
Copy-Item -LiteralPath docs/V06-HANDOVER.md -Destination "$output/Release-notes.md"
New-Item -ItemType Directory -Force "$output/docs" | Out-Null
Copy-Item -LiteralPath docs/V06-HANDOVER.md, docs/TRANSLATION-VALIDATION.md, docs/DISTRIBUTION-REVIEW.md -Destination "$output/docs"
& $signalPython scripts\license_inventory.py "$output/licenses"
if ($LASTEXITCODE -ne 0) { throw 'License inventory failed.' }
& $signalPython scripts\prune_release.py $output
if ($LASTEXITCODE -ne 0) { throw 'Packaging optimization failed.' }
Write-Host "Development build at $output/SIGNAL.exe. Keep _internal beside SIGNAL.exe."
