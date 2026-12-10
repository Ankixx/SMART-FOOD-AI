param([ValidateRange(1,65535)][int]$Port = 8000, [ipaddress]$BindAddress = '127.0.0.1')
$ErrorActionPreference = 'Stop'
$backend = (Resolve-Path (Join-Path $PSScriptRoot '..\backend')).Path
$python = (Resolve-Path (Join-Path $backend '.venv\Scripts\python.exe')).Path
if (-not (Test-Path -LiteralPath (Join-Path $backend '.env'))) { throw 'Configure backend\.env first.' }
$logs = Join-Path $PSScriptRoot '..\logs'
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$record = Join-Path $logs "backend-$Port.json"
$addresses = @([Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() |
    Where-Object { $_.OperationalStatus -eq 'Up' } |
    ForEach-Object { $_.GetIPProperties().UnicastAddresses } |
    Where-Object { $_.Address.AddressFamily -eq 'InterNetwork' } |
    ForEach-Object { $_.Address.IPAddressToString } | Sort-Object -Unique)
$bindIp = $BindAddress.IPAddressToString
if ($bindIp -ne '127.0.0.1' -and $bindIp -notin $addresses) {
    throw 'Select an IPv4 address assigned to an active local adapter.'
}
$networkIps = @($addresses | Where-Object { $_ -notlike '127.*' })
if ($networkIps.Count) { Write-Output "Active adapter IPv4 addresses: $($networkIps -join ', ')" }
$ready = "http://${bindIp}:$Port/api/v1/health/ready"
function Test-SmartFoodReadiness {
    try {
        $r = Invoke-RestMethod -Uri $ready -TimeoutSec 2
        return ($r.status -eq 'ready' -and $r.database -eq 'connected')
    } catch { return $false }
}
if (Test-Path -LiteralPath $record) {
    $state = Get-Content -LiteralPath $record -Raw | ConvertFrom-Json
    $existing = Get-Process -Id $state.pid -ErrorAction SilentlyContinue
    if ($existing -and $existing.Path -eq $python -and $existing.StartTime.ToUniversalTime().Ticks.ToString() -eq $state.started) {
        if (Test-SmartFoodReadiness) { Write-Output "SmartFood API is ready at $ready"; return }
        throw 'The managed backend is running but not ready. Check PostgreSQL or the backend log.'
    }
}
if ([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() |
    Where-Object { $_.Port -eq $Port }) { throw "Port $Port is already in use. The existing service was left running." }
$server = Start-Process -FilePath $python -ArgumentList "-m uvicorn app.main:app --host $bindIp --port $Port" -WorkingDirectory $backend -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logs "backend-$Port.out.log") -RedirectStandardError (Join-Path $logs "backend-$Port.err.log")
@{pid=$server.Id; started=$server.StartTime.ToUniversalTime().Ticks.ToString()} | ConvertTo-Json | Set-Content -LiteralPath $record
for ($attempt = 0; $attempt -lt 30; $attempt++) {
    if ($server.HasExited) { throw "Backend exited. See logs/backend-$Port.err.log." }
    if (Test-SmartFoodReadiness) { Write-Output "SmartFood API is ready at $ready"; return }
    Start-Sleep -Seconds 1
}
throw "Backend did not become ready. Check PostgreSQL and logs/backend-$Port.err.log. Use stop_smartfood.ps1 -Port $Port to stop it."
