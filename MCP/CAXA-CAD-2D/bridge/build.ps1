param([Parameter(Mandatory)][string]$Sdk)
$ErrorActionPreference='Stop'
if ($env:VSCMD_ARG_TGT_ARCH -ne 'x64' -or $env:VCToolsVersion -notlike '14.2*'){throw 'Use x64 VS v142 developer shell with MFC'}
$inc=Join-Path $Sdk Inc
$lib=Join-Path $Sdk Lib
if (!(Test-Path "$inc\dbmain.h")){throw 'CRX folder required'}
$dest=New-Item -ItemType Directory -Path (Join-Path $PSScriptRoot ('build-'+[guid]::NewGuid()))
Push-Location $dest
try {
    & cl.exe /nologo /EHsc /LD /MD /std:c++17 /DUNICODE /D_UNICODE /D_AFXDLL /D_AFXEXT /D_CCRXAPP /DNDEBUG /D_WINDOWS "/I$inc" "$PSScriptRoot\Trial.cpp" /link "/LIBPATH:$lib" Crx.lib CrxDb.lib CrxEdApi.lib CrxGe.lib CrxGi.lib /OUT:EATrial.crx
    if ($LASTEXITCODE){throw 'Build failed'}
    Get-FileHash .\EATrial.crx
} finally {Pop-Location}
