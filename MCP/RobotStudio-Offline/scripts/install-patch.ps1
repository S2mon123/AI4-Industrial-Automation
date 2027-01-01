param([string]$RobotStudioRoot=$env:ROBOTSTUDIO_ROOT,[string]$Workspace,[string]$RuntimeWorkspace,
      [string]$SettingsPath=$env:ENGIAXIS_RS_SETTINGS,[int]$Port=0,
      [switch]$AllowOfflineWrites,[switch]$ReadOnly,[string]$Python='python')
$ErrorActionPreference='Stop'
$moduleRoot=[IO.Path]::GetFullPath((Split-Path $PSScriptRoot -Parent))
if($AllowOfflineWrites -and $ReadOnly){throw 'Choose either read-only or explicit offline writes'}
function Assert-Local([string]$Path){
 if(![IO.Path]::IsPathRooted($Path)){throw 'An absolute local path is required'}
 $absolute=[IO.Path]::GetFullPath($Path)
 if($absolute.StartsWith('\\')){throw 'Network paths are not supported'}
 for($cursor=$absolute;$cursor;$cursor=[IO.Path]::GetDirectoryName($cursor)){
  if((Test-Path -LiteralPath $cursor) -and ((Get-Item -LiteralPath $cursor -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)){throw 'Reparse paths are not supported'}
 }
 return $absolute
}
if(!$SettingsPath){$SettingsPath=Join-Path $moduleRoot 'local-settings.json'}
$SettingsPath=Assert-Local $SettingsPath
$configureArgs=@((Join-Path $PSScriptRoot 'configure.py'),'--output',$SettingsPath,'--port',"$Port")
if($RobotStudioRoot){$configureArgs+=@('--robotstudio-root',$RobotStudioRoot)}
if($Workspace){$configureArgs+=@('--workspace',$Workspace)}
if($RuntimeWorkspace){$configureArgs+=@('--runtime-workspace',$RuntimeWorkspace)}
if($AllowOfflineWrites){$configureArgs+='--allow-offline-writes'}
if($ReadOnly){$configureArgs+='--read-only'}
$previewText=& $Python @configureArgs
if($LASTEXITCODE -ne 0){throw "Configuration preflight failed: $previewText"}
$preview=$previewText | ConvertFrom-Json
if(!$preview.ok){throw 'Configuration preflight failed'}
$RobotStudioRoot=Assert-Local $preview.result.robotstudio_root
$addin=Assert-Local (Join-Path $RobotStudioRoot 'Bin/Addins')
$names=@('EngiAxis.OfflineBootstrap031.dll','EngiAxis.OfflineBootstrap031.path','EngiAxis.Offline031.rsaddin')
$ownerPath=Join-Path $addin $names[1]
$receiptPath=Join-Path $moduleRoot 'install-receipt.json'
if(Test-Path -LiteralPath $ownerPath){
 $existing=Get-Content -Raw -Encoding UTF8 -LiteralPath $ownerPath | ConvertFrom-Json
 if($existing.owner -ne 'EngiAxisOffline031' -or [IO.Path]::GetFullPath($existing.module_root) -ne $moduleRoot){throw 'Another module owns this candidate installation'}
}else{
 foreach($name in $names){if(Test-Path -LiteralPath (Join-Path $addin $name)){throw 'Unowned candidate Add-In file exists'}}
}
$prebuilt=Join-Path $moduleRoot 'prebuilt'
foreach($name in @('EngiAxis.OfflineBootstrap031.dll','EngiAxis.RobotStudio031.dll','VcProvisioner.exe','VcProvisioner.exe.config')){
 if(!(Test-Path -LiteralPath (Join-Path $prebuilt $name))){throw "Missing candidate asset: $name"}
}
$backups=@{};$created=@()
foreach($path in @($SettingsPath,$receiptPath)+@($names | ForEach-Object {Join-Path $addin $_})){
 if(Test-Path -LiteralPath $path){$backups[$path]=[IO.File]::ReadAllBytes($path)}else{$created+=$path}
}
try{
 New-Item -ItemType Directory -Path $preview.result.workspace,$preview.result.runtime_workspace,$addin -Force | Out-Null
 foreach($directory in @($preview.result.workspace,$preview.result.runtime_workspace)){
  $probe=Join-Path $directory ('.engiaxis-write-probe-'+[Guid]::NewGuid().ToString('N'))
  $stream=[IO.File]::Open($probe,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
  $stream.Dispose();Remove-Item -LiteralPath $probe
 }
 $writeText=& $Python @configureArgs --write
 if($LASTEXITCODE -ne 0){throw "Private configuration write failed: $writeText"}
 $config=($writeText | ConvertFrom-Json).result
 $binary=[IO.File]::ReadAllBytes((Join-Path $prebuilt $names[0]));$target=Join-Path $addin $names[0]
 if(!(Test-Path -LiteralPath $target) -or [Convert]::ToBase64String([IO.File]::ReadAllBytes($target)) -ne [Convert]::ToBase64String($binary)){
  [IO.File]::WriteAllBytes($target,$binary)
 }
 @{owner='EngiAxisOffline031';module_root=$moduleRoot;settings_path=$SettingsPath} | ConvertTo-Json | Set-Content -LiteralPath $ownerPath -Encoding UTF8
 $assemblyPath=[Security.SecurityElement]::Escape($prebuilt)
 @"
<?xml version="1.0" encoding="utf-8"?>
<RobotStudioAddIn xmlns="urn:abb-robotics-robotstudio-addin" autoLoad="true">
 <ApplicationId>com.engiaxis.robotstudio.offline031</ApplicationId>
 <DisplayName>EngiAxis Offline 0.3.1 Candidate</DisplayName><DisplayVersion>0.3.1</DisplayVersion>
 <AddInType>General</AddInType><Assembly><FileName>EngiAxis.RobotStudio031.dll</FileName><Path>$assemblyPath</Path></Assembly>
 <MinimumHostVersion>25.3.11371.0</MinimumHostVersion><MaximumHostVersion>25.3.11371.0</MaximumHostVersion>
 <Dependencies>Station</Dependencies><Platform>x64</Platform>
</RobotStudioAddIn>
"@ | Set-Content -LiteralPath (Join-Path $addin $names[2]) -Encoding UTF8
 @{owner='EngiAxisOffline031';version='0.3.1';source=$moduleRoot;target=$addin;settings_path=$SettingsPath;files=$names} | ConvertTo-Json | Set-Content -LiteralPath $receiptPath -Encoding UTF8
}catch{
 foreach($path in $created){if(Test-Path -LiteralPath $path){Remove-Item -LiteralPath $path -Force}}
 foreach($path in $backups.Keys){[IO.File]::WriteAllBytes($path,$backups[$path])}
 throw
}
Write-Output ('Installed local 0.3.1 candidate. IPC port='+$config.port+'; offline writes='+$config.allow_offline_writes+'. Restart only the dedicated test RobotStudio instance.')
