param([ValidateRange(1,65535)][int]$Port = 8000, [string]$Device)
$ErrorActionPreference = 'Stop'
$url = "http://127.0.0.1:$Port/api/v1"
$ready = Invoke-RestMethod -Uri "$url/health/ready" -TimeoutSec 4
if ($ready.status -ne 'ready' -or $ready.database -ne 'connected') { throw 'Start the backend and check PostgreSQL first.' }
$adb = (Get-Command adb.exe -ErrorAction SilentlyContinue).Source
if (-not $adb) {
    $sdk = if ($env:ANDROID_HOME) { $env:ANDROID_HOME } elseif ($env:ANDROID_SDK_ROOT) { $env:ANDROID_SDK_ROOT } else { Join-Path $env:LOCALAPPDATA "Android\sdk" }
    $adb = (Resolve-Path (Join-Path $sdk "platform-tools\adb.exe")).Path
}
$devices = @(& $adb devices | ForEach-Object { if ($_ -match '^(\S+)\s+device\s*$') { $Matches[1] } })
if (-not $Device -and $devices.Count -eq 1) { $Device = $devices[0] }
if (-not $Device -or $Device -notin $devices) { throw 'Connect and authorize an Android device. Use -Device SERIAL if several are connected.' }
& $adb -s $Device reverse "tcp:$Port" "tcp:$Port"
if ($LASTEXITCODE) { throw 'Could not establish the Android USB reverse connection.' }
Push-Location (Join-Path $PSScriptRoot '..\mobile')
try {
    flutter.bat run -d $Device "--dart-define=API_BASE_URL=$url"
    exit $LASTEXITCODE
} finally { Pop-Location }
