$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$signalPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $signalPython)) {
    $signalBase = Get-Command python -ErrorAction SilentlyContinue
    if (-not $signalBase) {
        Write-Host 'Install Python 3.12 (64-bit) from https://www.python.org/downloads/windows/ and run Setup again.'
        exit 1
    }
    & $signalBase.Source -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create a local environment.' }
}
& $signalPython -m pip install --disable-pip-version-check -r requirements-lock.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency setup failed. Check the connection and retry.' }
Write-Host 'SIGNAL is ready. Open Start SIGNAL.cmd. AI model downloads are optional inside the app.'
