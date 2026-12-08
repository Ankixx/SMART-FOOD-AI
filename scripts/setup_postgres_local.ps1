# Interactive local PostgreSQL setup. Passwords are never placed in SQL or process arguments.
$ErrorActionPreference = "Stop"

Write-Host "SmartFood AI - PostgreSQL Local Setup" -ForegroundColor Cyan
Write-Host "This configures a local database role and backend/.env. It does not run migrations."

$psql = "C:\Program Files\PostgreSQL\19\bin\psql.exe"
if (-not (Test-Path -LiteralPath $psql)) {
    $psqlCommand = Get-Command psql.exe -ErrorAction SilentlyContinue
    if ($psqlCommand) { $psql = $psqlCommand.Source }
}
if (-not (Test-Path -LiteralPath $psql)) {
    throw "psql.exe was not found. Install PostgreSQL or add psql.exe to PATH."
}

function Read-DatabaseIdentifier([string]$prompt, [string]$defaultValue) {
    $value = Read-Host "$prompt (default: $defaultValue)"
    if ([string]::IsNullOrWhiteSpace($value)) { $value = $defaultValue }
    if ($value -notmatch '^[a-z_][a-z0-9_]{0,62}$') {
        throw "Invalid PostgreSQL identifier '$value'. Use lowercase letters, digits, and underscores; start with a letter or underscore."
    }
    return $value
}

function ConvertTo-PlainText([Security.SecureString]$secureValue) {
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureValue)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
}

function New-SecretHex {
    $bytes = New-Object byte[] 48
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) }
    finally { $rng.Dispose() }
    return ([BitConverter]::ToString($bytes) -replace '-', '').ToLowerInvariant()
}

$pgUser = Read-DatabaseIdentifier "PostgreSQL superuser name" "postgres"
$appUser = Read-DatabaseIdentifier "SmartFood application DB user" "smartfood"
$dbName = Read-DatabaseIdentifier "SmartFood database name" "smartfood_ai"

$databaseOwnerOutput = @(& $psql -X -h localhost -p 5432 -U $pgUser -d postgres -v ON_ERROR_STOP=1 -t -A -c "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = '$dbName';")
$ownerQueryExitCode = $LASTEXITCODE
if ($ownerQueryExitCode -ne 0) { throw "Could not inspect the target database." }
$databaseOwner = [string]::Join("`n", $databaseOwnerOutput).Trim()

$roleSql = "DO `$`$ BEGIN IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = '$appUser') THEN CREATE ROLE $appUser LOGIN; END IF; END `$`$;"
& $psql -X -h localhost -p 5432 -U $pgUser -d postgres -v ON_ERROR_STOP=1 -c $roleSql
if ($LASTEXITCODE -ne 0) { throw "Could not create or inspect the application role." }
& $psql -X -h localhost -p 5432 -U $pgUser -d postgres -v ON_ERROR_STOP=1 -c "ALTER ROLE $appUser LOGIN"
if ($LASTEXITCODE -ne 0) { throw "Could not enable application role login." }

# psql's \\password prompts without putting the password in a command line or SQL file.
& $psql -X -h localhost -p 5432 -U $pgUser -d postgres -v ON_ERROR_STOP=1 -c "\password $appUser"
if ($LASTEXITCODE -ne 0) { throw "Could not set the application role password." }

if ([string]::IsNullOrWhiteSpace($databaseOwner)) {
    & $psql -X -h localhost -p 5432 -U $pgUser -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $dbName OWNER $appUser"
    if ($LASTEXITCODE -ne 0) { throw "Could not create the target database." }
} elseif ($databaseOwner -ne $appUser) {
    throw "Database '$dbName' already exists and is owned by '$databaseOwner'. No ownership or data was changed."
}

& $psql -X -h localhost -p 5432 -U $pgUser -d postgres -v ON_ERROR_STOP=1 -c "GRANT ALL PRIVILEGES ON DATABASE $dbName TO $appUser"
if ($LASTEXITCODE -ne 0) { throw "Could not grant database privileges." }

$appPassSecure = Read-Host "Re-enter the application password for backend/.env" -AsSecureString
$appPassConfirm = Read-Host "Confirm the application password" -AsSecureString
$appPass = ConvertTo-PlainText $appPassSecure
$appPassCheck = ConvertTo-PlainText $appPassConfirm
if ($appPass -cne $appPassCheck) { throw "The two application password entries did not match. Run the script again to reset the role password." }
if ([string]::IsNullOrEmpty($appPass)) { throw "The application password cannot be empty." }

$encodedPass = [Uri]::EscapeDataString($appPass)
$databaseUrl = "postgresql+psycopg://${appUser}:${encodedPass}@localhost:5432/${dbName}"

# Verify the same credentials through psql's hidden password prompt before writing .env.
& $psql -X -h localhost -p 5432 -U $appUser -d $dbName -v ON_ERROR_STOP=1 -W -c "SELECT 1"
if ($LASTEXITCODE -ne 0) { throw "Database authentication failed. Check the password before writing backend/.env or running migrations." }

$envPath = Join-Path $PSScriptRoot "..\backend\.env"
$templatePath = Join-Path $PSScriptRoot "..\.env.example"
if (-not (Test-Path -LiteralPath $envPath)) {
    if (-not (Test-Path -LiteralPath $templatePath)) { throw "The root .env.example template was not found." }
    Copy-Item -LiteralPath $templatePath -Destination $envPath
}

$lines = @(Get-Content -LiteralPath $envPath)
$databaseUrlSet = $false
$jwtSecretSet = $false
$jwtRefreshSecretSet = $false
$updatedLines = foreach ($line in $lines) {
    if ($line -match '^\s*DATABASE_URL\s*=') {
        if (-not $databaseUrlSet) { "DATABASE_URL=$databaseUrl"; $databaseUrlSet = $true }
    } elseif ($line -match '^\s*JWT_SECRET_KEY\s*=') {
        if (-not $jwtSecretSet) {
            if ($line -match 'CHANGE_ME|your-secret|^\s*JWT_SECRET_KEY\s*=\s*["'']?["'']?\s*$') { "JWT_SECRET_KEY=$(New-SecretHex)" } else { $line }
            $jwtSecretSet = $true
        }
    } elseif ($line -match '^\s*JWT_REFRESH_SECRET_KEY\s*=') {
        if (-not $jwtRefreshSecretSet) {
            if ($line -match 'CHANGE_ME|your-secret|^\s*JWT_REFRESH_SECRET_KEY\s*=\s*["'']?["'']?\s*$') { "JWT_REFRESH_SECRET_KEY=$(New-SecretHex)" } else { $line }
            $jwtRefreshSecretSet = $true
        }
    } else { $line }
}
if (-not $databaseUrlSet) { $updatedLines += "DATABASE_URL=$databaseUrl" }
if (-not $jwtSecretSet) { $updatedLines += "JWT_SECRET_KEY=$(New-SecretHex)" }
if (-not $jwtRefreshSecretSet) { $updatedLines += "JWT_REFRESH_SECRET_KEY=$(New-SecretHex)" }
[IO.File]::WriteAllLines((Resolve-Path $envPath), [string[]]$updatedLines, [System.Text.UTF8Encoding]::new($false))

$appPass = $null
$appPassCheck = $null
Write-Host "Configured backend/.env and verified PostgreSQL connectivity. Next, run from backend/:" -ForegroundColor Green
Write-Host "  .\.venv\Scripts\alembic.exe upgrade head"
