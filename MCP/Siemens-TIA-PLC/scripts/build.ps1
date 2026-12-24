param(
    [string]$TiaRoot = $env:SIEMENS_TIA_V21_ROOT,
    [string]$OutputDirectory
)
$ErrorActionPreference = 'Stop'
$plugin = Split-Path -Parent $PSScriptRoot
if (-not $TiaRoot) { $TiaRoot = $env:TiaPortalLocation }
if (-not $TiaRoot) {
    $key = 'HKLM:\SOFTWARE\Siemens\Automation\_InstalledSW\TIAP21\Global'
    $TiaRoot = (Get-ItemProperty -LiteralPath $key -Name Path -ErrorAction SilentlyContinue).Path
}
if (-not $TiaRoot) { $TiaRoot = Join-Path $env:ProgramFiles 'Siemens\Automation\Portal V21' }
$api = Join-Path $TiaRoot 'PublicAPI\V21\net48'
foreach ($name in @('Siemens.Engineering.Base.dll','Siemens.Engineering.Step7.dll')) {
    if (-not (Test-Path -LiteralPath (Join-Path $api $name) -PathType Leaf)) {
        throw "Missing native TIA V21 API assembly: $name. Pass -TiaRoot with the installed Portal root."
    }
}
if (-not $OutputDirectory) { $OutputDirectory = Join-Path $plugin 'runtime\v21' }
$OutputDirectory = [System.IO.Path]::GetFullPath($OutputDirectory)
$intermediate = Join-Path $OutputDirectory 'obj'
$project = Join-Path $plugin 'src\v21\SiemensPlcMcp.csproj'
dotnet build $project -c Release --nologo -p:RestoreLockedMode=true -o $OutputDirectory "-p:BaseIntermediateOutputPath=$intermediate/" "-p:TiaPortalLocation=$TiaRoot"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Output "Local executable: $(Join-Path $OutputDirectory 'SiemensPlcMcp.exe')"
