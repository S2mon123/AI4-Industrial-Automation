param(
    [string]$PythonExecutable = 'python',
    [string]$PowerFactoryDirectory = '',
    [string]$WheelhouseDirectory = '',
    [switch]$Offline
)
$ErrorActionPreference = 'Stop'
$PackageRoot = [System.IO.Path]::GetFullPath((Split-Path -Parent $PSScriptRoot))
$EnvironmentDirectory = Join-Path $PackageRoot '.venv'
$EnvironmentPython = Join-Path $EnvironmentDirectory 'Scripts\python.exe'
$OwnershipRecordPath = Join-Path $PackageRoot '.pfbridge-install.json'
$CreatedEnvironment = $false
if (Test-Path -LiteralPath $OwnershipRecordPath) {
    try {
        $PreviousRecord = Get-Content -LiteralPath $OwnershipRecordPath -Raw | ConvertFrom-Json
        if ($PreviousRecord.schema -eq 1 -and $PreviousRecord.root -eq $PackageRoot -and $PreviousRecord.environment -eq $EnvironmentDirectory -and $PreviousRecord.created_environment -eq $true) {
            $CreatedEnvironment = $true
        }
    } catch { $CreatedEnvironment = $false }
}
if (-not (Test-Path -LiteralPath $EnvironmentPython)) {
    & $PythonExecutable -m venv $EnvironmentDirectory
    if ($LASTEXITCODE -ne 0) { throw 'Unable to create the Python environment' }
    $CreatedEnvironment = $true
}
$Record = @{ schema = 1; root = $PackageRoot; environment = $EnvironmentDirectory; created_environment = $CreatedEnvironment }
$Record | ConvertTo-Json | Set-Content -LiteralPath $OwnershipRecordPath -Encoding utf8
if ($Offline) {
    if (-not $WheelhouseDirectory) {
        $WheelhouseDirectory = Join-Path $PackageRoot 'wheelhouse'
        if (-not (Test-Path -LiteralPath $WheelhouseDirectory)) {
            $CandidateRoot = Split-Path -Parent (Split-Path -Parent $PackageRoot)
            $WheelhouseDirectory = Join-Path $CandidateRoot 'wheelhouse'
        }
    }
    if (-not (Test-Path -LiteralPath $WheelhouseDirectory)) { throw 'Offline wheelhouse was not found' }
    & $EnvironmentPython -m pip install --no-index --find-links $WheelhouseDirectory --require-hashes -r (Join-Path $PackageRoot 'requirements-lock.txt')
} else {
    & $EnvironmentPython -m pip install ($PackageRoot + '[mcp]')
}
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
$ConfigurationPath = Join-Path $PackageRoot 'config.local.json'
if (-not (Test-Path -LiteralPath $ConfigurationPath)) {
    $Configuration = @{
        python_executable = $EnvironmentPython
        allow_write = $false
        artifact_root = (Join-Path $PackageRoot 'runs')
        timeout_seconds = 60
    }
    if ($PowerFactoryDirectory) { $Configuration.install_dir = $PowerFactoryDirectory }
    $Configuration | ConvertTo-Json | Set-Content -LiteralPath $ConfigurationPath -Encoding utf8
}
$McpConfiguration = @{
    mcpServers = @{
        powerfactory = @{
            command = $EnvironmentPython
            args = @('-m', 'powerfactory_bridge.mcp_server', '--config', $ConfigurationPath)
            cwd = $PackageRoot
        }
    }
}
$McpConfiguration | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $PackageRoot 'mcp.installed.json') -Encoding utf8
& $EnvironmentPython -m powerfactory_bridge.cli --config $ConfigurationPath health
if ($LASTEXITCODE -ne 0) { throw 'Environment check failed. Read the structured error above' }
Write-Output 'Installed. The generated mcp.installed.json contains this machine''s launch configuration.'

