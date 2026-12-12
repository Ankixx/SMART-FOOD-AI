param([ValidateSet('Start','Stop')][string]$Action='Start')
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
Set-Location $root
$record=Join-Path $root 'logs/demo-processes.json'
if($Action -eq 'Stop') {
 if(Test-Path $record) {
  $saved=Get-Content $record -Raw | ConvertFrom-Json
  foreach($item in $saved) {
   if(-not $item -or -not $item.pid){continue}
   $proc=Get-Process -Id $item.pid -ErrorAction SilentlyContinue
   if($proc -and $proc.Path -eq $item.path -and $proc.StartTime.ToUniversalTime().Ticks.ToString() -eq $item.started) {
    & taskkill.exe /PID $proc.Id /T /F | Out-Null
   }
  }
  Remove-Item -LiteralPath $record
 }
 & "$PSScriptRoot/stop_smartfood.ps1"
 Write-Output 'Managed demo services stopped. Database and data preserved.'
 exit
}
& "$PSScriptRoot/start_smartfood.ps1" -BindAddress 10.96.247.85
$records=@()
if(Test-Path $record){$saved=Get-Content $record -Raw | ConvertFrom-Json; $records=@($saved | Where-Object { $_.pid })}
foreach($service in @(
 @{port=8085;exe="$root/backend/.venv/Scripts/python.exe";args='scripts/serve_demo_apk.py --host 10.96.247.85';cwd=$root;name='apk-demo'},
 @{port=5174;exe=(Get-Command node.exe).Source;args='node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5174 --strictPort';cwd="$root/apps/admin-web";name='admin-demo'}
)) {
 if([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() | Where-Object Port -eq $service.port) {
  Write-Output "Port $($service.port) already listening; existing service preserved."
  continue
 }
 $env:VITE_API_BASE_URL='http://10.96.247.85:8000/api/v1'
 $proc=Start-Process -FilePath $service.exe -ArgumentList $service.args -WorkingDirectory $service.cwd -WindowStyle Hidden -PassThru -RedirectStandardOutput "$root/logs/$($service.name).out.log" -RedirectStandardError "$root/logs/$($service.name).err.log"
 $records+=@{pid=$proc.Id;path=$proc.Path;started=$proc.StartTime.ToUniversalTime().Ticks.ToString()}
}
ConvertTo-Json -InputObject @($records) | Set-Content $record
Write-Output 'APK: http://10.96.247.85:8085/smartfood-ai-debug.apk'
Write-Output 'API: http://10.96.247.85:8000/api/v1/docs'
Write-Output 'Admin (this computer): http://localhost:5174'
