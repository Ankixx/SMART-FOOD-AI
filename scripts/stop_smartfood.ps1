param([ValidateRange(1,65535)][int]$Port = 8000)
$ErrorActionPreference = 'Stop'
$record = Join-Path $PSScriptRoot "..\logs\backend-$Port.json"
if (-not (Test-Path -LiteralPath $record)) { Write-Output 'No managed backend recorded.'; return }
$python = (Resolve-Path (Join-Path $PSScriptRoot '..\backend\.venv\Scripts\python.exe')).Path
$state = Get-Content -LiteralPath $record -Raw | ConvertFrom-Json
$server = Get-Process -Id $state.pid -ErrorAction SilentlyContinue
if ($server -and $server.Path -eq $python -and $server.StartTime.ToUniversalTime().Ticks.ToString() -eq $state.started) {
    # On Windows a venv python launcher can own a child interpreter.
    & taskkill.exe /PID $server.Id /T /F | Out-Null
    if ($LASTEXITCODE) { throw 'Could not stop the managed backend.' }
}
Remove-Item -LiteralPath $record
Write-Output 'No managed backend remains. PostgreSQL was left running.'
