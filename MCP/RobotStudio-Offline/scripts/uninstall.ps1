param([Parameter(Mandatory=$true)][string]$RobotStudioRoot)
$ErrorActionPreference='Stop'
$moduleRoot=[IO.Path]::GetFullPath((Split-Path $PSScriptRoot -Parent))
$receipt=Join-Path $moduleRoot 'install-receipt.json'
if(!(Test-Path -LiteralPath $receipt)){Write-Output 'Candidate is not installed';return}
$value=Get-Content -Raw -LiteralPath $receipt | ConvertFrom-Json
$expected=[IO.Path]::GetFullPath((Join-Path $RobotStudioRoot 'Bin/Addins'))
$allowed=@('EngiAxis.OfflineBootstrap03.dll','EngiAxis.OfflineBootstrap03.path','EngiAxis.Offline03.rsaddin')
if($value.owner -ne 'EngiAxisOffline03' -or $value.source -ne $moduleRoot -or $value.target -ne $expected -or @($value.files | Where-Object {$_ -notin $allowed}).Count -ne 0 -or $value.files.Count -ne 3){throw 'Invalid ownership receipt'}
$owner=Join-Path $expected $allowed[1]
if(!(Test-Path -LiteralPath $owner) -or [IO.Path]::GetFullPath((Get-Content -Raw -LiteralPath $owner).Trim()) -ne $moduleRoot){throw 'Installation owner mismatch'}
foreach($name in $allowed){$path=Join-Path $expected $name;if(Test-Path -LiteralPath $path){Remove-Item -LiteralPath $path}}
Remove-Item -LiteralPath $receipt
Write-Output 'Removed only candidate Add-In files; retained private workspace, credentials and all other plugins.'
