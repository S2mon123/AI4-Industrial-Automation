param([string]$TiaRoot = $env:SIEMENS_TIA_V21_ROOT)
$ErrorActionPreference = 'Stop'
if ($TiaRoot) { $env:SIEMENS_TIA_V21_ROOT = $TiaRoot }
$plugin = Split-Path -Parent $PSScriptRoot
$build = Join-Path $env:TEMP ("PlcDemo-" + [guid]::NewGuid())
& "$PSScriptRoot\build.ps1" -TiaRoot $TiaRoot -OutputDirectory $build
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python "$PSScriptRoot\smoke_v21_lad.py" "$build\SiemensPlcMcp.exe" "$plugin\examples\v21-lad\offline-example.json"
exit $LASTEXITCODE
