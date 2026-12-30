param([string]$ConfigFile)
$ErrorActionPreference='Stop'
$moduleRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$privatePython=Join-Path $moduleRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $privatePython -PathType Leaf)) { throw 'Run scripts/Install.ps1 with a Python 3.12 interpreter first.' }
if (-not $ConfigFile) { $ConfigFile=Join-Path $moduleRoot 'local.json' }
if (-not (Test-Path -LiteralPath $ConfigFile -PathType Leaf)) { throw 'Create an explicit private configuration with scripts/Configure.ps1 first.' }
& $privatePython -u (Join-Path $moduleRoot 'start_mcp.py') --config ([IO.Path]::GetFullPath($ConfigFile))
exit $LASTEXITCODE
