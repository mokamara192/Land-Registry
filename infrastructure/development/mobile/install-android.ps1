param([switch]$AcceptSdkLicenses)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
if (-not $AcceptSdkLicenses) { throw 'Review https://developer.android.com/studio/terms and explicitly pass -AcceptSdkLicenses to install.' }
$toolRoot = Join-Path $PSScriptRoot '.runtime'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
New-Item -ItemType Directory -Path $toolRoot -Force | Out-Null
# Keep the SDK path short enough for legacy Windows SDK/JAR path limits.
$sdkRoot = Join-Path $projectRoot '.runtime\sdk'
$javaRoot = Join-Path $toolRoot 'jdk'
$toolZip = Join-Path $toolRoot 'commandlinetools.zip'
$javaZip = Join-Path $toolRoot 'jdk.zip'
function Get-VerifiedArchive($url, $path, $digest) {
    if (-not (Test-Path -LiteralPath $path) -or (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $digest.ToLowerInvariant()) {
        & curl.exe --fail --location --silent --show-error --retry 2 --connect-timeout 20 --max-time 1800 --continue-at - --output $path $url
        if ($LASTEXITCODE -ne 0) { throw 'Download interrupted; resumable archive retained.' }
    }
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $digest.ToLowerInvariant()) { throw 'Archive checksum mismatch; file retained for inspection.' }
}
function Expand-VerifiedArchive($path, $destination) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archiveRoot = [IO.Path]::GetFullPath($destination).TrimEnd('\') + '\'
    $workspaceTools = [IO.Path]::GetFullPath($projectRoot).TrimEnd('\') + '\'
    if (-not $archiveRoot.StartsWith($workspaceTools, [StringComparison]::OrdinalIgnoreCase)) { throw 'Archive target is outside the project workspace.' }
    $archive = [IO.Compression.ZipFile]::OpenRead($path)
    try {
        foreach ($entry in $archive.Entries) {
            $expandedPath = [IO.Path]::GetFullPath((Join-Path $destination $entry.FullName))
            if (-not $expandedPath.StartsWith($archiveRoot, [StringComparison]::OrdinalIgnoreCase)) { throw 'Archive entry escapes its destination.' }
            if ($entry.FullName.EndsWith('/')) { [IO.Directory]::CreateDirectory($expandedPath) | Out-Null; continue }
            [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($expandedPath)) | Out-Null
            # Re-extract only verified archives into their dedicated tool directory; no cleanup/delete.
            $inputStream = $entry.Open()
            $outputStream = [IO.File]::Open($expandedPath, [IO.FileMode]::Create)
            try { $inputStream.CopyTo($outputStream) } finally { $inputStream.Dispose(); $outputStream.Dispose() }
        }
    } finally { $archive.Dispose() }
}
Get-VerifiedArchive 'https://dl.google.com/android/repository/commandlinetools-win-15859902_latest.zip' $toolZip '90ae805d20434428bffcb699c290860f19bb5f66a67e6b330067e3de801fb04a'
$assets = Invoke-RestMethod -Uri 'https://api.adoptium.net/v3/assets/version/17.0.20.1%2B1?architecture=x64&heap_size=normal&image_type=jdk&jvm_impl=hotspot&os=windows&vendor=eclipse'
$jdkPackage = $assets[0].binaries[0].package
if (-not $jdkPackage.link.StartsWith('https://github.com/adoptium/temurin17-binaries/releases/download/') -or $jdkPackage.checksum -notmatch '^[a-f0-9]{64}$') { throw 'Unexpected official JDK download metadata.' }
Get-VerifiedArchive $jdkPackage.link $javaZip $jdkPackage.checksum
if (-not (Test-Path -LiteralPath $javaRoot)) { Expand-VerifiedArchive $javaZip $javaRoot }
$jdkDirectory = Get-ChildItem -LiteralPath $javaRoot -Directory
if ($jdkDirectory.Count -ne 1) { throw 'Expected one verified JDK directory.' }
$env:JAVA_HOME = $jdkDirectory[0].FullName
$env:ANDROID_HOME = $sdkRoot
$commandRoot = Join-Path $sdkRoot 'tools'
Expand-VerifiedArchive $toolZip $commandRoot
$manager = Join-Path $commandRoot 'cmdline-tools\bin\sdkmanager.bat'
$log = Join-Path $toolRoot 'sdk-install.log'
# Explicit caller acceptance is required above; no global environment or existing SDK changes.
$ErrorActionPreference = 'Continue' # Windows PowerShell reports native stderr warnings as errors.
1..100 | ForEach-Object { 'y' } | & $manager "--sdk_root=$sdkRoot" --licenses *> $log
$licenceExit = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($licenceExit -ne 0) { throw 'SDK licence registration failed; inspect sdk-install.log.' }
$ErrorActionPreference = 'Continue'
& $manager "--sdk_root=$sdkRoot" 'platform-tools' 'platforms;android-36' 'build-tools;36.0.0' 'ndk;27.1.12297006' 'cmake;3.22.1' *>> $log
$installExit = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($installExit -ne 0) { throw 'SDK installation failed; inspect sdk-install.log.' }
@{ javaHome=$env:JAVA_HOME; androidHome=$sdkRoot; jdkSha256=$jdkPackage.checksum; commandToolsSha256='90ae805d20434428bffcb699c290860f19bb5f66a67e6b330067e3de801fb04a' } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $toolRoot 'toolchain.json') -Encoding UTF8
Write-Output 'Verified project-local Android SDK and JDK installed; global configuration unchanged.'
