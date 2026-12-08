# Interactive local PostgreSQL 19 setup helper (never stores or echoes passwords in code)
Write-Host "SmartFood AI - PostgreSQL 19 Local Setup Helper" -ForegroundColor Cyan
Write-Host "This script creates the local .env file and verifies PostgreSQL connectivity without storing passwords in Git."

$psql = "C:\Program Files\PostgreSQL\19\bin\psql.exe"
if (-not (Test-Path $psql)) {
    Write-Error "psql.exe not found at $psql"
    exit 1
}

$pgUser = Read-Host "Enter PostgreSQL superuser name (default: postgres)"
if ([string]::IsNullOrWhiteSpace($pgUser)) { $pgUser = "postgres" }

$appUser = Read-Host "Enter SmartFood application DB user (default: smartfood)"
if ([string]::IsNullOrWhiteSpace($appUser)) { $appUser = "smartfood" }

$dbName = Read-Host "Enter SmartFood database name (default: smartfood_ai)"
if ([string]::IsNullOrWhiteSpace($dbName)) { $dbName = "smartfood_ai" }

$appPassSecure = Read-Host "Enter password for '$appUser'" -AsSecureString
$bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($appPassSecure)
$appPass = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)

$sql = @"
DO \$\$
BEGIN
   IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = '$appUser') THEN
      CREATE ROLE $appUser LOGIN PASSWORD '$appPass';
   END IF;
END
\$\$;
SELECT 'CREATE DATABASE $dbName OWNER $appUser' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '$dbName')\gexec
GRANT ALL PRIVILEGES ON DATABASE $dbName TO $appUser;
"@

$tmpSql = [System.IO.Path]::GetTempFileName()
Set-Content -Path $tmpSql -Value $sql -Encoding UTF8
& $psql -h localhost -p 5432 -U $pgUser -f $tmpSql
Remove-Item -Force $tmpSql -ErrorAction SilentlyContinue

$envPath = Join-Path $PSScriptRoot "..\backend\.env"
if (-not (Test-Path $envPath)) {
    Copy-Item (Join-Path $PSScriptRoot "..\.env.example") $envPath
}

$jwt1 = [Convert]::ToBase64String((1..48 | ForEach-Object { Get-Random -Maximum 256 }))
$jwt2 = [Convert]::ToBase64String((1..48 | ForEach-Object { Get-Random -Maximum 256 }))
$dbUrl = "postgresql+psycopg://${appUser}:${appPass}@localhost:5432/${dbName}"

$content = Get-Content $envPath -Raw
$content = $content -replace 'DATABASE_URL=".*"', "DATABASE_URL=`"$dbUrl`""
$content = $content -replace 'JWT_SECRET_KEY=".*"', "JWT_SECRET_KEY=`"$jwt1`""
$content = $content -replace 'JWT_REFRESH_SECRET_KEY=".*"', "JWT_REFRESH_SECRET_KEY=`"$jwt2`""
Set-Content -Path $envPath -Value $content -Encoding UTF8

Write-Host "Configured backend/.env. Next run inside backend/:" -ForegroundColor Green
Write-Host "  .\.venv\Scripts\alembic.exe upgrade head"
