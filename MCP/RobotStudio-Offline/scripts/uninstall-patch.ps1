param([string]$RobotStudioRoot)
$ErrorActionPreference='Stop'
$moduleRoot=[IO.Path]::GetFullPath((Split-Path $PSScriptRoot -Parent))
$receiptPath=Join-Path $moduleRoot 'install-receipt.json'
if(!(Test-Path -LiteralPath $receiptPath)){Write-Output 'Candidate is not installed';return}
$receipt=Get-Content -Raw -Encoding UTF8 -LiteralPath $receiptPath | ConvertFrom-Json
$allowed=@('EngiAxis.OfflineBootstrap031.dll','EngiAxis.OfflineBootstrap031.path','EngiAxis.Offline031.rsaddin')
if(!$RobotStudioRoot){$RobotStudioRoot=Split-Path (Split-Path $receipt.target -Parent) -Parent}
$expected=[IO.Path]::GetFullPath((Join-Path $RobotStudioRoot 'Bin/Addins'))
if($receipt.owner -ne 'EngiAxisOffline031' -or $receipt.source -ne $moduleRoot -or $receipt.target -ne $expected -or @($receipt.files | Where-Object {$_ -notin $allowed}).Count -ne 0 -or $receipt.files.Count -ne 3){throw 'Invalid installation receipt'}
$ownerPath=Join-Path $expected $allowed[1]
$owner=Get-Content -Raw -Encoding UTF8 -LiteralPath $ownerPath | ConvertFrom-Json
if($owner.owner -ne 'EngiAxisOffline031' -or [IO.Path]::GetFullPath($owner.module_root) -ne $moduleRoot){throw 'Candidate owner changed; no files removed'}
foreach($name in $allowed){$path=Join-Path $expected $name;if(Test-Path -LiteralPath $path){Remove-Item -LiteralPath $path}}
Remove-Item -LiteralPath $receiptPath
Write-Output 'Removed only 0.3.1 candidate files. Private settings, workspaces and other versions retained.'
