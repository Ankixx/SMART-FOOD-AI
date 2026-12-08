param(
    [string]$DatabaseName = "smartfood_ai",
    [string]$Username = "smartfood",
    [string]$PgHost = "localhost",
    [int]$Port = 5432
)

if (-not (Get-Command pg_dump -ErrorAction SilentlyContinue)) {
    Write-Error "pg_dump not found on PATH. Install PostgreSQL client tools before running DB backups."
    exit 1
}

$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$backupDir = Join-Path $PSScriptRoot "..\backups"
New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
$outFile = Join-Path $backupDir "pg_${DatabaseName}_$timestamp.dump"

& pg_dump -h $PgHost -p $Port -U $Username -F c -f $outFile $DatabaseName
if ($LASTEXITCODE -ne 0) {
    Write-Error "pg_dump failed with exit code $LASTEXITCODE"
    exit $LASTEXITCODE
}

Write-Output "PostgreSQL backup saved to: $outFile"
