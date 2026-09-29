$ErrorActionPreference = 'Stop'
$toolchain = Get-Content -LiteralPath (Join-Path $PSScriptRoot '.runtime\toolchain.json') -Raw | ConvertFrom-Json
$env:JAVA_HOME = $toolchain.javaHome
$env:ANDROID_HOME = $toolchain.androidHome
$env:PATH = (Join-Path $env:JAVA_HOME 'bin') + ';' + $env:PATH
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
Push-Location (Join-Path $projectRoot 'apps\mobile\android')
try {
    $buildLog = Join-Path $PSScriptRoot '.runtime\android-build.log'
    $ErrorActionPreference = 'Continue'
    & .\gradlew.bat :app:assembleDebug --no-daemon --max-workers=2 '-PreactNativeArchitectures=arm64-v8a' '-Dorg.gradle.jvmargs=-Xmx3g -XX:MaxMetaspaceSize=1g' '-Pkotlin.compiler.execution.strategy=in-process' *> $buildLog
    $buildExit = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($buildExit -ne 0) { throw 'Android build failed; inspect .runtime/android-build.log. Existing sources and toolchain retained.' }
    Write-Output 'Android arm64 development APK compiled successfully; native device acceptance remains separate.'
} finally { Pop-Location }
