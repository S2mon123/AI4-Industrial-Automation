param()
$ErrorActionPreference = 'Stop'
$PackageRoot = [System.IO.Path]::GetFullPath((Split-Path -Parent $PSScriptRoot))
$RecordPath = Join-Path $PackageRoot '.pfbridge-install.json'
if (-not (Test-Path -LiteralPath $RecordPath)) { throw 'Installer ownership record is missing' }
$Record = Get-Content -LiteralPath $RecordPath -Raw | ConvertFrom-Json
$ExpectedEnvironment = [System.IO.Path]::GetFullPath((Join-Path $PackageRoot '.venv'))
$RecordedEnvironment = [System.IO.Path]::GetFullPath($Record.environment)
if ($Record.schema -ne 1 -or [System.IO.Path]::GetFullPath($Record.root) -ne $PackageRoot -or $RecordedEnvironment -ne $ExpectedEnvironment) {
    throw 'Ownership record does not match the package directory'
}
if (-not $RecordedEnvironment.StartsWith($PackageRoot + [System.IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw 'Environment path is outside the package'
}
if ((Test-Path -LiteralPath $RecordedEnvironment) -and $Record.created_environment -eq $true) {
    $EnvironmentItem = Get-Item -LiteralPath $RecordedEnvironment -Force
    if (($EnvironmentItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'Refusing to remove a linked environment directory' }
    Remove-Item -LiteralPath $RecordedEnvironment -Recurse -Force
} elseif (Test-Path -LiteralPath (Join-Path $RecordedEnvironment 'Scripts\python.exe')) {
    & (Join-Path $RecordedEnvironment 'Scripts\python.exe') -m pip uninstall --yes powerfactory-bridge
    if ($LASTEXITCODE -ne 0) { throw 'Unable to uninstall the connector from the reused environment' }
}
$GeneratedMcpPath = Join-Path $PackageRoot 'mcp.installed.json'
if (Test-Path -LiteralPath $GeneratedMcpPath) { Remove-Item -LiteralPath $GeneratedMcpPath -Force }
Remove-Item -LiteralPath $RecordPath -Force
Write-Output 'Uninstalled the connector. Environments created by this installer were removed. Reused environments, configuration, source, reports, and offline workspaces were preserved.'

