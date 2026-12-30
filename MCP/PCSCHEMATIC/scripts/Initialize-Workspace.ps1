param([Parameter(Mandatory=$true)][string]$Workspace)
$ErrorActionPreference='Stop'
$workspacePath=[IO.Path]::GetFullPath($Workspace)
if (Test-Path -LiteralPath $workspacePath) { throw 'Choose a new empty path; existing directories are preserved.' }
New-Item -ItemType Directory -Path $workspacePath | Out-Null
foreach ($name in @('inputs','plans','outputs')) { New-Item -ItemType Directory -Path (Join-Path $workspacePath $name) | Out-Null }
'{"purpose":"disposable-pcs-workspace"}' | Set-Content -LiteralPath (Join-Path $workspacePath '.pcs-isolated-workspace.json') -Encoding UTF8
Write-Output "Initialized isolated workspace: $workspacePath"
