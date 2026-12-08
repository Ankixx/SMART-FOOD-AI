$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$backupDir = Join-Path $PSScriptRoot "..\backups\backup_$timestamp"
New-Item -ItemType Directory -Force -Path $backupDir | Out-Null

$exclude = @("node_modules", ".venv", ".mlvenv", "backups", "dist", "build", ".dart_tool", "__pycache__", ".git")
Get-ChildItem -Path (Join-Path $PSScriptRoot "..") -Force | Where-Object { $exclude -notcontains $_.Name } | ForEach-Object {
    Copy-Item -Path $_.FullName -Destination $backupDir -Recurse -Force
}

Write-Output "Backup created at: $backupDir"
