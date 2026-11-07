# Install the official Android packages for a persistent BingPhone emulator.
# Run on Windows after installing Android SDK command-line tools.
[CmdletBinding()]
param(
    [string]$SdkRoot = "$env:LOCALAPPDATA\Android\Sdk",
    [string]$JavaRoot = 'C:\Program Files\JetBrains\IntelliJ IDEA 2024.1.7\jbr'
)

$ErrorActionPreference = 'Stop'
$taskSdkManager = Join-Path $SdkRoot 'cmdline-tools\latest\bin\avdmanager.bat'
if (-not (Test-Path -LiteralPath $taskSdkManager)) { throw 'Install Android SDK command-line tools first.' }
if (-not (Test-Path -LiteralPath "$JavaRoot\bin\java.exe")) { throw 'Provide -JavaRoot pointing to a Java 17 or newer installation.' }
$env:JAVA_HOME = $JavaRoot
$env:ANDROID_HOME = $SdkRoot

function Get-AndroidImageArchive {
    param([string]$Url, [string]$Destination, [long]$Size)
    # Google's download endpoint supports byte ranges. Fetch eight independent
    # chunks, then check their sizes and the package checksum before extraction.
    $taskChunkSize = [long][math]::Ceiling($Size / 8.0)
    $taskCurlConfig = @()
    $taskParts = @()
    for ($taskIndex = 0; $taskIndex -lt 8; $taskIndex++) {
        $taskStart = $taskIndex * $taskChunkSize
        $taskEnd = [math]::Min($Size - 1, $taskStart + $taskChunkSize - 1)
        $taskPartPath = "$Destination.part$taskIndex"
        $taskParts += @{ Path=$taskPartPath; Size=($taskEnd - $taskStart + 1) }
        if ($taskIndex -gt 0) { $taskCurlConfig += 'next' }
        $taskCurlConfig += 'fail', 'location', 'silent', 'show-error'
        $taskCurlConfig += 'connect-timeout = 15', 'max-time = 1800', 'retry = 2'
        $taskCurlConfig += ('url = "' + $Url + '"')
        $taskCurlConfig += ('range = "' + $taskStart + '-' + $taskEnd + '"')
        $taskCurlConfig += ('output = "' + $taskPartPath.Replace('\', '/') + '"')
    }
    $taskConfigPath = "$Destination.curl.txt"
    $taskCurlConfig | Set-Content -LiteralPath $taskConfigPath -Encoding ascii
    & curl.exe --parallel --parallel-max 8 --config $taskConfigPath
    if ($LASTEXITCODE -ne 0) { throw 'Android image download failed.' }
    foreach ($taskPart in $taskParts) {
        if ((Get-Item -LiteralPath $taskPart.Path).Length -ne $taskPart.Size) { throw 'Android image chunk size mismatch.' }
    }
    $taskOutput = [System.IO.File]::Open($Destination, [System.IO.FileMode]::Create)
    try {
        foreach ($taskPart in $taskParts) {
            $taskInput = [System.IO.File]::OpenRead($taskPart.Path)
            try { $taskInput.CopyTo($taskOutput) } finally { $taskInput.Dispose() }
        }
    } finally { $taskOutput.Dispose() }
}

# URLs and SHA-1 checksums from Google's repository metadata on 2026-10-07.
$taskPackages = @(
    @{ File='platform-tools_r37.0.1-win.zip'; Base='https://dl.google.com/android/repository/'; Hash='e03e78b1d80b396f1c3358e31251cb31740e1110'; Target=$SdkRoot },
    @{ File='emulator-windows_x64-16428233.zip'; Base='https://dl.google.com/android/repository/'; Hash='488ed747e82de7e9bb5247becd1ac043c7e5e85d'; Target=$SdkRoot },
    @{ File='x86_64-35_r09.zip'; Base='https://dl.google.com/android/repository/sys-img/google_apis_playstore/'; Hash='2f0054868e6aab3c098acd3decba17a82aed4176'; Size=1762061559; Target=(Join-Path $SdkRoot 'system-images\android-35\google_apis_playstore') }
)
foreach ($taskPackage in $taskPackages) {
    $taskArchive = Join-Path $env:TEMP ("bing-" + $taskPackage.File)
    $taskValid = (Test-Path -LiteralPath $taskArchive) -and ((Get-FileHash -LiteralPath $taskArchive -Algorithm SHA1).Hash.ToLowerInvariant() -eq $taskPackage.Hash)
    if (-not $taskValid) {
        Write-Host "Downloading $($taskPackage.File)"
        if ($taskPackage.Size) {
            Get-AndroidImageArchive -Url ($taskPackage.Base + $taskPackage.File) -Destination $taskArchive -Size $taskPackage.Size
        } else {
            & curl.exe -fLsS --connect-timeout 15 --max-time 1800 --speed-limit 1024 --speed-time 60 --retry 2 ($taskPackage.Base + $taskPackage.File) -o $taskArchive
            if ($LASTEXITCODE -ne 0) { throw "Download failed: $($taskPackage.File)" }
        }
        if ((Get-FileHash -LiteralPath $taskArchive -Algorithm SHA1).Hash.ToLowerInvariant() -ne $taskPackage.Hash) { throw "Checksum mismatch: $($taskPackage.File)" }
    }
    Write-Host "Extracting $($taskPackage.File)"
    Expand-Archive -LiteralPath $taskArchive -DestinationPath $taskPackage.Target -Force
}

# The emulator archive has source.properties but no package.xml. Unlike the
# platform tools and system image, the SDK manager needs explicit generic
# package registration for avdmanager to recognize this manually installed SDK.
$taskEmulatorMetadata = Join-Path $SdkRoot 'emulator\package.xml'
if (-not (Test-Path -LiteralPath $taskEmulatorMetadata)) {
    $taskRepositoryPath = Join-Path $env:TEMP 'bing-android-repository.xml'
    if (-not (Test-Path -LiteralPath $taskRepositoryPath)) {
        & curl.exe -fLsS --connect-timeout 15 --max-time 60 'https://dl.google.com/android/repository/repository2-3.xml' -o $taskRepositoryPath
        if ($LASTEXITCODE -ne 0) { throw 'Could not download official SDK registration metadata.' }
    }
    [xml]$taskRepository = Get-Content -LiteralPath $taskRepositoryPath -Raw
    [xml]$taskMetadata = @'
<sdk:repository xmlns:sdk="http://schemas.android.com/repository/android/common/02" xmlns:generic="http://schemas.android.com/repository/android/generic/02" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <localPackage path="emulator" obsolete="false">
    <type-details xsi:type="generic:genericDetailsType"/>
    <revision><major>37</major><minor>2</minor><micro>12</micro></revision>
    <display-name>Android Emulator</display-name>
    <uses-license ref="android-sdk-license"/>
  </localPackage>
</sdk:repository>
'@
    $taskLicense = $taskRepository.SelectSingleNode('//*[local-name()="license" and @id="android-sdk-license"]')
    if (-not $taskLicense) { throw 'Official SDK license metadata is missing.' }
    $taskMetadata.DocumentElement.PrependChild($taskMetadata.ImportNode($taskLicense, $true)) | Out-Null
    $taskMetadata.Save($taskEmulatorMetadata)
}

& "$SdkRoot\emulator\emulator.exe" -accel-check
if ($LASTEXITCODE -ne 0) { throw 'Android emulator acceleration is unavailable; check Windows Hypervisor Platform.' }

# Preserve an existing AVD and its signed-in app data.
$taskAvdList = & $taskSdkManager list avd -c
if ($LASTEXITCODE -ne 0) { throw 'Could not list Android virtual devices.' }
if ($taskAvdList -notcontains 'BingPhone') {
    'no' | & $taskSdkManager create avd --name BingPhone --package 'system-images;android-35;google_apis_playstore;x86_64' --device pixel_7
    if ($LASTEXITCODE -ne 0) { throw 'Could not create BingPhone.' }
}
Write-Host 'BingPhone is ready. Start it with scripts/start_android.ps1.'
