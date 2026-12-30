param(
    [Parameter(Mandatory=$true)][string]$Python,
    [Parameter(Mandatory=$true)][string]$Destination
)
$ErrorActionPreference='Stop'
$moduleRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$wheelPath=[IO.Path]::GetFullPath($Destination)
if (Test-Path -LiteralPath $wheelPath) { throw 'Choose a new cache directory; existing caches are preserved.' }
& $Python -c "import sys,struct; assert sys.version_info[:2] == (3,12); assert struct.calcsize('P') == 8"
if ($LASTEXITCODE -ne 0) { throw 'Python3.12 x64 required for the locked Windows wheels.' }
New-Item -ItemType Directory -Path $wheelPath | Out-Null
$savedTemp=$env:TEMP
$savedTmp=$env:TMP
$taskTemp=Join-Path $wheelPath '.download-temp'
New-Item -ItemType Directory -Path $taskTemp | Out-Null
try {
    $env:TEMP=$taskTemp
    $env:TMP=$taskTemp
    & $Python -m pip download --disable-pip-version-check --no-cache-dir --only-binary=:all: --require-hashes -r (Join-Path $moduleRoot 'requirements.lock') --dest $wheelPath
    if ($LASTEXITCODE -ne 0) { throw 'Hash-locked wheel download failed. Partial files were preserved.' }
    Write-Output ('Prepared external offline cache: '+$wheelPath)
} finally {
    $env:TEMP=$savedTemp
    $env:TMP=$savedTmp
}
