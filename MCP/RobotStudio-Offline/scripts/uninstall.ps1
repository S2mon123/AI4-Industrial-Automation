param([string]$RobotStudioRoot)
& (Join-Path $PSScriptRoot 'uninstall-patch.ps1') -RobotStudioRoot $RobotStudioRoot
