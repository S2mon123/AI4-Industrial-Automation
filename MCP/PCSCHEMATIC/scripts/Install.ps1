param(
    [Parameter(Mandatory=$true)][string]$Python,
    [string]$Wheelhouse,
    [switch]$Offline
)
$ErrorActionPreference = 'Stop'
$moduleRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$venvPath = Join-Path $moduleRoot '.venv'
if (Test-Path -LiteralPath $venvPath) { throw 'Private .venv already exists. Preserve it or choose a fresh extracted package.' }
$wheelPath=$null
if ($Wheelhouse) {
    $wheelPath=[IO.Path]::GetFullPath($Wheelhouse)
    if (-not (Test-Path -LiteralPath $wheelPath -PathType Container)) { throw 'Explicit wheelhouse is missing.' }
} elseif ($Offline) {
    $wheelPath=Join-Path $moduleRoot 'wheelhouse'
    if (-not (Test-Path -LiteralPath $wheelPath -PathType Container)) { throw 'Offline mode needs a complete wheelhouse. Fetch it separately with Prepare-Wheelhouse.ps1.' }
}
$savedTemp=$env:TEMP
$savedTmp=$env:TMP
$privateTemp=Join-Path $moduleRoot '.install-temp'
if (Test-Path -LiteralPath $privateTemp) { throw 'Private install temp already exists; preserve it and choose a fresh package.' }
New-Item -ItemType Directory -Path $privateTemp | Out-Null
try {
$env:TEMP=$privateTemp
$env:TMP=$privateTemp
& $Python -c "import sys,struct; assert sys.version_info[:2] == (3,12), 'Python 3.12 required'; assert struct.calcsize('P') == 8, 'Python 3.12 x64 required'"
if ($LASTEXITCODE -ne 0) { throw 'Interpreter version check failed' }
& $Python -m venv $venvPath
if ($LASTEXITCODE -ne 0) { throw 'Private environment creation failed' }
$privatePython = Join-Path $venvPath 'Scripts\python.exe'
if ($wheelPath) {
    & $privatePython -m pip install --disable-pip-version-check --no-cache-dir --no-index --find-links $wheelPath --require-hashes -r (Join-Path $moduleRoot 'requirements.lock')
} else {
    & $privatePython -m pip install --disable-pip-version-check --no-cache-dir --require-hashes -r (Join-Path $moduleRoot 'requirements.lock')
}
if ($LASTEXITCODE -ne 0) { throw 'Hash-locked private install failed; preserve this partial environment for diagnosis.' }
Write-Output "Installed private environment: $privatePython"
} finally {
    $env:TEMP=$savedTemp
    $env:TMP=$savedTmp
}
