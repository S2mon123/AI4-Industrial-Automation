$ErrorActionPreference='Stop'
$moduleRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if (-not (Test-Path -LiteralPath (Join-Path $moduleRoot 'pyproject.toml'))) { throw 'Plugin identity missing.' }
$targetPath=[IO.Path]::GetFullPath((Join-Path $moduleRoot '.venv'))
if (-not $targetPath.StartsWith($moduleRoot+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) { throw 'Target is outside this module.' }
for ($attempt=0; $attempt -lt 3 -and (Test-Path -LiteralPath $targetPath); $attempt++) {
    $nodes=@(Get-Item -LiteralPath $targetPath)+@(Get-ChildItem -LiteralPath $targetPath -Force -Recurse)
    foreach ($node in $nodes) {
        $resolved=[IO.Path]::GetFullPath($node.FullName)
        if ($resolved -ne $targetPath -and -not $resolved.StartsWith($targetPath+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) { throw 'Cleanup node escaped private environment.' }
        if ($node.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Refusing reparse point.' }
    }
    foreach ($node in @($nodes | Where-Object { -not $_.PSIsContainer })) {
        Remove-Item -LiteralPath $node.FullName -Force -ErrorAction Stop
    }
    foreach ($node in @($nodes | Where-Object { $_.PSIsContainer } | Sort-Object { $_.FullName.Length } -Descending)) {
        try { [IO.Directory]::Delete($node.FullName,$false) }
        catch { if ($attempt -ge 2) { throw } }
    }
    if (Test-Path -LiteralPath $targetPath) { Start-Sleep -Milliseconds 250 }
}
if (Test-Path -LiteralPath $targetPath) { throw 'Private environment still exists; cleanup was not verified.' }
Write-Output 'Private Python removed. Workspaces, evidence, CAD installation and shared client settings preserved.'
