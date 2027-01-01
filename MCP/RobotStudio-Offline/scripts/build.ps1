param([string]$RobotStudioRoot=$env:ROBOTSTUDIO_ROOT)
$ErrorActionPreference='Stop'
if(!$RobotStudioRoot){throw 'Specify -RobotStudioRoot or ROBOTSTUDIO_ROOT'}
$moduleRoot=Split-Path $PSScriptRoot -Parent
$exe=Join-Path $RobotStudioRoot 'Bin/RobotStudio.exe'
if(!(Test-Path -LiteralPath $exe) -or (Get-Item -LiteralPath $exe).VersionInfo.FileVersion -ne '25.3.11371.0'){throw 'Requires RobotStudio Build 25.3.11371.0'}
$out=Join-Path $moduleRoot 'prebuilt'
foreach($project in @('EngiAxis.RobotStudio/EngiAxis.RobotStudio.csproj','Bootstrap/Bootstrap.csproj','VcProvisioner/VcProvisioner.csproj')){
 dotnet build (Join-Path $moduleRoot "src/$project") -c Release -o $out "-p:RobotStudioRoot=$RobotStudioRoot" '-p:DebugType=None' '-p:DebugSymbols=false' '-p:Deterministic=true' "-p:PathMap=$moduleRoot=/_/RobotStudio-Offline" --nologo
 if($LASTEXITCODE -ne 0){throw "Build failed: $project"}
}
Get-ChildItem -LiteralPath $out -Filter '*.pdb' | ForEach-Object {Remove-Item -LiteralPath $_.FullName}
python (Join-Path $PSScriptRoot 'lock-assets.py')
if($LASTEXITCODE -ne 0){throw 'Asset locking failed'}
