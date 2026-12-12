[CmdletBinding()]
param(
    [string]$Python = 'python.exe',
    [string]$VenvPath = (Join-Path $env:LOCALAPPDATA 'SiemensTiaPlugins\upper-computer\mcp-venv'),
    [switch]$SmokeTest
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

function Invoke-Python([string]$Interpreter, [string[]]$Arguments) {
    & $Interpreter @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Python exited with code $LASTEXITCODE." }
}

if (-not (Get-Command $Python -ErrorAction SilentlyContinue)) {
    throw 'Install Python 3.12 or later and make python.exe available, or pass -Python with its full path.'
}
Invoke-Python $Python @('-c', 'import sys; assert sys.version_info >= (3, 12), "Python 3.12+ is required"; print(sys.version.split()[0])')
$venvPython = Join-Path $VenvPath 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf)) {
    Invoke-Python $Python @('-m', 'venv', $VenvPath)
}
Invoke-Python $venvPython @('-m', 'pip', 'install', '--disable-pip-version-check', '-r', (Join-Path $root 'requirements.txt'))
Invoke-Python $venvPython @('-m', 'pip', 'check')
Invoke-Python $venvPython @((Join-Path $root 'src\server.py'), '--selftest')
if ($SmokeTest) {
    Invoke-Python $venvPython @((Join-Path $root 'tests\smoke.py'))
}
Write-Output "MCP environment ready: $venvPython"
