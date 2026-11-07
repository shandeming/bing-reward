[CmdletBinding()]
param(
    [string]$SdkRoot = "$env:LOCALAPPDATA\Android\Sdk",
    [string]$JavaRoot = 'C:\Program Files\JetBrains\IntelliJ IDEA 2024.1.7\jbr',
    [switch]$Headless
)
$ErrorActionPreference = 'Stop'
$env:ANDROID_HOME = $SdkRoot
$env:JAVA_HOME = $JavaRoot
$taskEmulator = Join-Path $SdkRoot 'emulator\emulator.exe'
if (-not (Test-Path -LiteralPath $taskEmulator)) { throw 'Run setup_android.ps1 first.' }
$taskAdb = Join-Path $SdkRoot 'platform-tools\adb.exe'
$taskArgs = @('-avd', 'BingPhone', '-port', '5554')
if ($Headless) { $taskArgs += '-no-window' }
$taskDevices = & $taskAdb devices
if (-not ($taskDevices -match '^emulator-5554\s')) {
    if ($Headless) {
        Start-Process -FilePath $taskEmulator -ArgumentList $taskArgs -WindowStyle Hidden | Out-Null
    } else {
        # The visible Android window is needed for the initial interactive sign-in.
        Start-Process -FilePath $taskEmulator -ArgumentList $taskArgs | Out-Null
    }
}
Write-Host 'Waiting for Android to finish booting...'
$taskDeadline = [DateTime]::UtcNow.AddMinutes(3)
$taskBootReady = $false
while ([DateTime]::UtcNow -lt $taskDeadline) {
    $taskBootState = & $taskAdb -s emulator-5554 shell getprop sys.boot_completed 2>$null
    if ($LASTEXITCODE -eq 0 -and $taskBootState -contains '1') { $taskBootReady = $true; break }
    Start-Sleep -Seconds 2
}
if (-not $taskBootReady) { throw 'Android did not finish booting within three minutes.' }
$taskAvdName = & $taskAdb -s emulator-5554 emu avd name
if ($LASTEXITCODE -ne 0 -or $taskAvdName -notcontains 'BingPhone') { throw 'Port 5554 is occupied by another virtual device.' }
Write-Host 'BingPhone is ready. Install Bing and sign in once.'
Write-Host 'Start Appium in this shell with: appium --address 127.0.0.1'
