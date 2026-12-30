param(
    [Parameter(Mandatory=$true)][string]$Executable,
    [Parameter(Mandatory=$true)][string]$Workspace,
    [string]$Runtime,
    [string]$ConfigFile,
    [switch]$EnableNativeLaunch,
    [switch]$AllowWrite
)
$ErrorActionPreference='Stop'
$moduleRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$vendorExe=[IO.Path]::GetFullPath($Executable)
$workspacePath=[IO.Path]::GetFullPath($Workspace)
if (-not $Runtime) { $Runtime=Join-Path $workspacePath '.pcs-runtime' }
$runtimePath=[IO.Path]::GetFullPath($Runtime)
if (-not $ConfigFile) { $ConfigFile=Join-Path $moduleRoot 'local.json' }
$configPath=[IO.Path]::GetFullPath($ConfigFile)
if (Test-Path -LiteralPath $configPath) { throw 'Configuration already exists; choose a new ConfigFile. Existing configuration was preserved.' }
if (-not (Test-Path -LiteralPath $vendorExe -PathType Leaf)) { throw 'Selected executable does not exist.' }
$version=(Get-Item -LiteralPath $vendorExe).VersionInfo.FileVersion
if ($version -notmatch '^17[\.,]') { throw ('Only PCSCHEMATIC V17 is supported; selected executable reports '+$version) }
if (-not (Test-Path -LiteralPath ([IO.Path]::ChangeExtension($vendorExe,'.tlb')) -PathType Leaf)) { throw 'The selected V17 executable has no adjacent type library.' }
if ($EnableNativeLaunch -and -not (Test-Path -LiteralPath (Join-Path ([IO.Path]::GetDirectoryName($vendorExe)) '.engiaxis-private-installation.json'))) { throw 'Native launch requires an owned vendor copy created by scripts/prepare_private_installation.py. Original installation was preserved.' }
if (-not (Test-Path -LiteralPath $workspacePath)) { & (Join-Path $PSScriptRoot 'Initialize-Workspace.ps1') -Workspace $workspacePath }
if (-not (Test-Path -LiteralPath (Join-Path $workspacePath '.pcs-isolated-workspace.json'))) { throw 'Choose a new isolated workspace; existing unmarked folders are preserved.' }
if (-not (Test-Path -LiteralPath $runtimePath)) { New-Item -ItemType Directory -Path $runtimePath | Out-Null }
$config=[ordered]@{workspace=$workspacePath;runtime=$runtimePath;executable=$vendorExe;expected_major=17;allow_write=[bool]$AllowWrite;native_launch=[bool]$EnableNativeLaunch;timeout=1200}
$config | ConvertTo-Json | Set-Content -LiteralPath $configPath -Encoding UTF8
Write-Output ('Created private V17 configuration: '+$configPath)
Write-Output ('Native launch: '+[bool]$EnableNativeLaunch+'; writes: '+[bool]$AllowWrite)
Write-Output 'Use start_mcp.py --config <this file>, cli.py --config <this file>, or PCSCHEMATIC_CONFIG. No shared host configuration was modified.'
