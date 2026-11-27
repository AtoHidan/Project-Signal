param([switch]$IncludeSemanticModels)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
$signalPython = Join-Path $PWD '.venv\Scripts\python.exe'
New-Item -ItemType Directory -Path samples, validation -Force | Out-Null
Add-Type -AssemblyName System.Speech
$signalVoice = New-Object System.Speech.Synthesis.SpeechSynthesizer
$signalVoice.SetOutputToWaveFile((Join-Path $PWD 'samples\english-synthetic.wav'))
$signalVoice.Speak('This is a synthetic test recording. The scene changes while the circle moves. Now the animation is speeding up. This is the final test moment.')
$signalVoice.Dispose()
& $signalPython scripts\fetch_fixture.py
if ($LASTEXITCODE -ne 0) { throw 'Greek fixture download failed.' }
& $signalPython scripts\make_sample.py
if ($LASTEXITCODE -ne 0) { throw 'Synthetic animation generation failed.' }
& $signalPython -c "from signal_studio.models import download; download('validation/models','tiny',print)"
if ($LASTEXITCODE -ne 0) { throw 'Tiny model download failed.' }
if ($IncludeSemanticModels) {
    & $signalPython -c "from signal_studio.intelligence import download; download('validation/models','vision',print); download('validation/models','writer',print)"
    if ($LASTEXITCODE -ne 0) { throw 'Optional semantic model download failed.' }
}
Write-Host 'Technical fixtures ready. These are not representative gameplay. Licenses are documented in THIRD_PARTY.md.'
