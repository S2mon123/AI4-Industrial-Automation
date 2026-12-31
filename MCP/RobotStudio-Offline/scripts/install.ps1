param([Parameter(Mandatory=$true)][string]$RobotStudioRoot,
      [string]$Workspace,[string]$RuntimeWorkspace,[int]$Port=47745)
$ErrorActionPreference='Stop'
$moduleRoot=[IO.Path]::GetFullPath((Split-Path $PSScriptRoot -Parent))
$exe=Join-Path $RobotStudioRoot 'Bin/RobotStudio.exe'
if(!(Test-Path -LiteralPath $exe) -or (Get-Item -LiteralPath $exe).VersionInfo.FileVersion -ne '25.3.11371.0'){throw 'Requires RobotStudio Build 25.3.11371.0'}
if($Port -lt 1024 -or $Port -gt 65535){throw 'Invalid IPC port'}
function Assert-Local([string]$Path){
 $absolute=[IO.Path]::GetFullPath($Path)
 if($absolute.StartsWith('\\')){throw 'Network paths are not accepted'}
 for($cursor=$absolute;$cursor;$cursor=[IO.Path]::GetDirectoryName($cursor)){
  if((Test-Path -LiteralPath $cursor) -and ((Get-Item -LiteralPath $cursor -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)){throw 'Reparse paths are not accepted'}
 }
 return $absolute
}
$addin=Assert-Local (Join-Path $RobotStudioRoot 'Bin/Addins')
$names=@('EngiAxis.OfflineBootstrap03.dll','EngiAxis.OfflineBootstrap03.path','EngiAxis.Offline03.rsaddin')
$settings=Join-Path $moduleRoot 'local-settings.json'
$receipt=Join-Path $moduleRoot 'install-receipt.json'
$owner=Join-Path $addin $names[1]
if(Test-Path -LiteralPath $owner){if([IO.Path]::GetFullPath((Get-Content -Raw -LiteralPath $owner).Trim()) -ne $moduleRoot){throw 'Another module owns this installation'}}else{
 foreach($name in $names){if(Test-Path -LiteralPath (Join-Path $addin $name)){throw 'Unowned candidate file exists'}}
}
# Validate ownership and all configuration before changing any existing files.
$config=@{}
if(Test-Path -LiteralPath $settings){$old=Get-Content -Raw -LiteralPath $settings | ConvertFrom-Json;foreach($p in $old.PSObject.Properties){$config[$p.Name]=$p.Value}}
if(!$Workspace){$Workspace=if($config.workspace){$config.workspace}else{Join-Path $moduleRoot 'workspace'}}
if(!$RuntimeWorkspace){$RuntimeWorkspace=if($config.runtime_workspace){$config.runtime_workspace}else{Join-Path ([IO.Path]::GetPathRoot($moduleRoot)) ('EngiAxis-RS03-'+[Guid]::NewGuid().ToString('N').Substring(0,10))}}
$Workspace=Assert-Local $Workspace;$RuntimeWorkspace=Assert-Local $RuntimeWorkspace
if($RuntimeWorkspace -match '[^\x00-\x7F]'){throw 'RW6 runtime workspace must use ASCII characters'}
if($config.token -and $config.token.Length -lt 32){throw 'Invalid existing credential'}
if(!$config.token){$bytes=New-Object byte[] 32;$rng=[Security.Cryptography.RandomNumberGenerator]::Create();$rng.GetBytes($bytes);$rng.Dispose();$config.token=[Convert]::ToBase64String($bytes)}
$config.port=$Port;$config.workspace=$Workspace;$config.runtime_workspace=$RuntimeWorkspace;$config.robotstudio_root=[IO.Path]::GetFullPath($RobotStudioRoot)
$prebuilt=Join-Path $moduleRoot 'prebuilt'
foreach($file in @('EngiAxis.RobotStudio03.dll','EngiAxis.OfflineBootstrap03.dll','VcProvisioner.exe')){if(!(Test-Path -LiteralPath (Join-Path $prebuilt $file))){throw "Missing native asset: $file"}}
$backups=@{};$created=@()
foreach($path in @($settings,$receipt)+@($names | ForEach-Object {Join-Path $addin $_})){
 if(Test-Path -LiteralPath $path){$backups[$path]=[IO.File]::ReadAllBytes($path)}else{$created+=$path}
}
try{
 New-Item -ItemType Directory -Path $Workspace,$RuntimeWorkspace,$addin -Force | Out-Null
 $config | ConvertTo-Json | Set-Content -LiteralPath $settings -Encoding UTF8
 $identity=[Security.Principal.WindowsIdentity]::GetCurrent().Name
 & icacls.exe $settings /inheritance:r /grant:r "${identity}:(F)" | Out-Null
 if($LASTEXITCODE -ne 0){throw 'Could not restrict credential ACL'}
 $binary=[IO.File]::ReadAllBytes((Join-Path $prebuilt $names[0]))
 $binaryTarget=Join-Path $addin $names[0]
 if(!(Test-Path -LiteralPath $binaryTarget) -or [Convert]::ToBase64String([IO.File]::ReadAllBytes($binaryTarget)) -ne [Convert]::ToBase64String($binary)){
  [IO.File]::WriteAllBytes($binaryTarget,$binary)
 }
 $moduleRoot | Set-Content -LiteralPath $owner -Encoding UTF8
 $escaped=[Security.SecurityElement]::Escape($prebuilt)
 @"
<?xml version="1.0" encoding="utf-8"?>
<RobotStudioAddIn xmlns="urn:abb-robotics-robotstudio-addin" autoLoad="true">
 <ApplicationId>com.engiaxis.robotstudio.offline03</ApplicationId>
 <DisplayName>EngiAxis Offline 0.3</DisplayName><DisplayVersion>0.3.0</DisplayVersion>
 <AddInType>General</AddInType><Assembly><FileName>EngiAxis.RobotStudio03.dll</FileName><Path>$escaped</Path></Assembly>
 <MinimumHostVersion>25.3.11371.0</MinimumHostVersion><MaximumHostVersion>25.3.11371.0</MaximumHostVersion>
 <Dependencies>Station</Dependencies><Platform>x64</Platform>
</RobotStudioAddIn>
"@ | Set-Content -LiteralPath (Join-Path $addin $names[2]) -Encoding UTF8
 @{owner='EngiAxisOffline03';source=$moduleRoot;target=$addin;files=$names} | ConvertTo-Json | Set-Content -LiteralPath $receipt -Encoding UTF8
}catch{
 foreach($path in $created){if(Test-Path -LiteralPath $path){Remove-Item -LiteralPath $path -Force}}
 foreach($path in $backups.Keys){[IO.File]::WriteAllBytes($path,$backups[$path])}
 throw
}
Write-Output 'Installed EngiAxis RobotStudio 0.3 candidate; restart a dedicated RobotStudio instance.'
