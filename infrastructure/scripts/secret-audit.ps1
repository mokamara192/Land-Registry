<#
.SYNOPSIS
    Audits the repository and runtime surfaces for leaked credentials.

.DESCRIPTION
    Checks that no development secret from .env has found its way into tracked
    source, exported configuration, container logs, readiness payloads or token
    diagnostics.

    The values it searches for are the local development placeholders. They are
    worthless outside a developer's own machine, but a placeholder appearing
    somewhere it should not is exactly the mistake that later becomes a real
    secret in the same place.

.EXAMPLE
    pwsh -NoProfile -File ./infrastructure/scripts/secret-audit.ps1
#>
[CmdletBinding()]
param(
    [string] $ApiBaseUrl = 'http://localhost:8000'
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Net.Http

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$script:Checks = 0
$script:Failures = @()

function Assert-Condition {
    param([string] $Name, [bool] $Condition, [string] $Detail = '')
    $script:Checks++
    if ($Condition) {
        Write-Host ('  PASS  ' + $Name) -ForegroundColor Green
        if ($Detail) { Write-Host ('        ' + $Detail) -ForegroundColor DarkGray }
    }
    else {
        Write-Host ('  FAIL  ' + $Name) -ForegroundColor Red
        if ($Detail) { Write-Host ('        ' + $Detail) -ForegroundColor DarkGray }
        $script:Failures += $Name
    }
}

function Write-Heading {
    param([string] $Text)
    Write-Host ''
    Write-Host $Text -ForegroundColor Cyan
    Write-Host ('-' * $Text.Length) -ForegroundColor DarkGray
}

# Read the actual secret values from .env so the audit tracks reality rather
# than a hard-coded list that can drift.
$envPath = Join-Path $repoRoot '.env'
if (-not (Test-Path $envPath)) {
    Write-Host 'No .env present; nothing to audit.' -ForegroundColor Yellow
    exit 0
}

$secretKeys = @(
    'POSTGRES_PASSWORD',
    'KEYCLOAK_ADMIN_PASSWORD',
    'KEYCLOAK_WEB_CLIENT_SECRET',
    'KEYCLOAK_TEST_CLIENT_SECRET',
    # PR2-M1 identity-administration service account (server-side only)
    'KEYCLOAK_ADMIN_SERVICE_CLIENT_SECRET',
    'KEYCLOAK_DEMO_USER_PASSWORD',
    'WEB_SESSION_SECRET',
    'S3_SECRET_KEY',
    # PR1-M7 Fabric development network
    'FABRIC_ADAPTER_TOKEN',
    'FABRIC_COUCHDB_PASSWORD'
)

$secrets = @{}
foreach ($line in Get-Content $envPath) {
    if ($line -match '^\s*#') { continue }
    if ($line -notmatch '=') { continue }
    $parts = $line -split '=', 2
    $key = $parts[0].Trim()
    $value = $parts[1].Trim()
    if ($secretKeys -contains $key -and $value) { $secrets[$key] = $value }
}

Write-Host ''
Write-Host 'SL-DLRBVP - secret leakage audit' -ForegroundColor White
Write-Host "Tracking $($secrets.Count) development secret value(s) from .env" -ForegroundColor DarkGray

# -----------------------------------------------------------------------------
Write-Heading '1. Tracked source files'

# .env itself is git-ignored and is the legitimate home for these values.
# The object-store config is a known, documented exception: its credentials must
# match .env, and the file is development-only. It is checked separately.
$sourceFiles = Get-ChildItem -Path $repoRoot -Recurse -File -ErrorAction SilentlyContinue |
Where-Object {
    $_.FullName -notmatch '\\node_modules\\|\\\.next\\|\\\.git\\|\\dist\\|\\build\\|\\__pycache__\\' -and
    $_.Extension -in '.py', '.ts', '.tsx', '.js', '.mjs', '.json', '.yml', '.yaml', '.md', '.sh', '.ps1', '.gradle', '.plist', '.swift', '.toml' -and
    $_.Name -ne '.env'
}

foreach ($key in $secrets.Keys) {
    $value = $secrets[$key]
    $hits = @()
    foreach ($file in $sourceFiles) {
        $match = Select-String -Path $file.FullName -Pattern ([regex]::Escape($value)) -SimpleMatch -List -ErrorAction SilentlyContinue
        if ($match) { $hits += $file.FullName.Replace("$repoRoot\", '') }
    }

    # s3-config.json is the one documented place a dev credential is mirrored.
    $unexpected = $hits | Where-Object { $_ -notmatch 'objectstore\\s3-config\.json$' }

    Assert-Condition "no source file contains the $key value" ($unexpected.Count -eq 0) `
    ($(if ($unexpected) { 'found in: ' + ($unexpected -join ', ') } else { 'clean' }))
}

# PR1-M7: no private key or Fabric identity material in tracked source.
$keyHits = @()
foreach ($file in $sourceFiles) {
    if (Select-String -Path $file.FullName -Pattern '-----BEGIN (EC |RSA |ENCRYPTED )?PRIVATE KEY-----' -List -ErrorAction SilentlyContinue) {
        $keyHits += $file.FullName.Replace("$repoRoot\", '')
    }
}
Assert-Condition 'no source file contains a PEM private key' ($keyHits.Count -eq 0) `
($(if ($keyHits) { 'found in: ' + ($keyHits -join ', ') } else { 'clean' }))
$identityFiles = Get-ChildItem -Path (Join-Path $repoRoot 'blockchain') -Recurse -File -ErrorAction SilentlyContinue |
Where-Object { $_.FullName -notmatch '\\node_modules\\|\\dist\\' -and ($_.Name -match '_sk$|\.pem$|\.key$|\.crt$|\.block$|\.id$') }
Assert-Condition 'no Fabric identity, certificate or genesis block in blockchain/' ($identityFiles.Count -eq 0) `
($(if ($identityFiles) { 'found: ' + (($identityFiles | ForEach-Object { $_.Name }) -join ', ') } else { 'clean' }))

# -----------------------------------------------------------------------------
# Git ignore rules are verified by git-ignore-audit.ps1, which proves the rule
# itself functions rather than inferring it from a command's exit code.
# Duplicating that here produced false failures, because `git ls-files
# --error-unmatch` exits non-zero for an untracked file — which is the correct
# and desired outcome.
Write-Host ''
Write-Host 'Git ignore verification: see infrastructure/scripts/git-ignore-audit.ps1' -ForegroundColor DarkGray

# -----------------------------------------------------------------------------
Write-Heading '2. .env.example contains placeholders only'

$examplePath = Join-Path $repoRoot '.env.example'
$exampleText = Get-Content $examplePath -Raw
$realValueInExample = $false
# A value that announces itself as a placeholder is fine in .env.example.
# Anything else appearing there verbatim is not: it would look like a real,
# reusable secret to whoever copies the file.
$placeholderPattern = 'change[-_ ]?me|placeholder|example|replace[-_ ]?me|your[-_ ]'
foreach ($key in $secrets.Keys) {
    $value = $secrets[$key]
    if ($value -notmatch $placeholderPattern -and $exampleText.Contains($value)) {
        $realValueInExample = $true
        Write-Host "        $key value appears verbatim in .env.example" -ForegroundColor DarkGray
    }
}
Assert-Condition '.env.example holds no non-placeholder secret' (-not $realValueInExample)

# -----------------------------------------------------------------------------
Write-Heading '3. Readiness and diagnostic payloads'

function Get-Body {
    param([string] $Url)
    $client = New-Object System.Net.Http.HttpClient
    try {
        $client.Timeout = [TimeSpan]::FromSeconds(30)
        $response = $client.GetAsync($Url).GetAwaiter().GetResult()
        return $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
    }
    catch { return '' }
    finally { $client.Dispose() }
}

$payloads = @{
    '/health'                 = Get-Body "$ApiBaseUrl/health"
    '/health/ready'           = Get-Body "$ApiBaseUrl/health/ready"
    '/api/v1/prototype-info'  = Get-Body "$ApiBaseUrl/api/v1/prototype-info"
    '/api/v1/auth/config'     = Get-Body "$ApiBaseUrl/api/v1/auth/config"
    '/openapi.json'           = Get-Body "$ApiBaseUrl/openapi.json"
}

foreach ($path in $payloads.Keys) {
    $body = $payloads[$path]
    if (-not $body) {
        Write-Host "  INFO  $path not reachable, skipped" -ForegroundColor DarkGray
        continue
    }
    $leaked = @()
    foreach ($key in $secrets.Keys) {
        if ($body.Contains($secrets[$key])) { $leaked += $key }
    }
    Assert-Condition "$path exposes no secret value" ($leaked.Count -eq 0) `
    ($(if ($leaked) { 'leaked: ' + ($leaked -join ', ') } else { 'clean' }))

    # A bearer token must never appear in a diagnostic payload either.
    Assert-Condition "$path contains no JWT" (-not ($body -match 'eyJ[A-Za-z0-9_-]{10,}\.'))
}

# -----------------------------------------------------------------------------
Write-Heading '4. Container logs'

function Get-ContainerLogs {
    <#
    Returns the container's combined output and whether docker itself succeeded.

    Docker writes application stderr — ordinary uvicorn and Keycloak startup
    lines — to the stderr stream. Piping `2>&1` through PowerShell turns every
    one of those into an ErrorRecord, which previously made this audit report
    failures for perfectly normal output.

    Redirecting to files keeps the streams separate and lets the EXIT CODE be
    the authority on whether docker worked, while still scanning both streams
    for secrets. Genuine docker failures are therefore still reported.
    #>
    param([string] $ContainerName)

    $stdoutFile = [System.IO.Path]::GetTempFileName()
    $stderrFile = [System.IO.Path]::GetTempFileName()
    try {
        $process = Start-Process -FilePath 'docker' -ArgumentList @('logs', $ContainerName) `
            -NoNewWindow -Wait -PassThru `
            -RedirectStandardOutput $stdoutFile -RedirectStandardError $stderrFile

        $stdout = Get-Content $stdoutFile -Raw -ErrorAction SilentlyContinue
        $stderr = Get-Content $stderrFile -Raw -ErrorAction SilentlyContinue

        return [pscustomobject]@{
            ExitCode = $process.ExitCode
            # Both streams are scanned: a secret leaked to stderr counts.
            Text     = "$stdout`n$stderr"
            StdErr   = $stderr
        }
    }
    finally {
        Remove-Item $stdoutFile, $stderrFile -ErrorAction SilentlyContinue
    }
}

#: Containers whose logs must be auditable. One-shot containers may legitimately
#: have exited, but they must still exist.
$containersToAudit = @('sl-dlrbvp-api', 'sl-dlrbvp-keycloak-init', 'sl-dlrbvp-web')
# PR1-M7: the Fabric profile is optional. Its containers are audited when they exist.
foreach ($optional in @('sl-dlrbvp-fabric-gateway', 'sl-dlrbvp-anchor-worker', 'sl-dlrbvp-fabric-chaincode',
        'sl-dlrbvp-fabric-peer-nla', 'sl-dlrbvp-fabric-peer-dla', 'sl-dlrbvp-fabric-orderer')) {
    & docker inspect --format '{{.Name}}' $optional *> $null
    if ($LASTEXITCODE -eq 0) { $containersToAudit += $optional }
    else { Write-Host "  INFO  $optional not present (fabric profile not started)" -ForegroundColor DarkGray }
}

foreach ($container in $containersToAudit) {
    $result = Get-ContainerLogs $container

    # A real docker failure (container missing, daemon down) is an audit
    # failure, not something to shrug off: an unreadable log cannot be cleared.
    if ($result.ExitCode -ne 0) {
        Assert-Condition "$container logs are readable" $false `
        ("docker exited $($result.ExitCode): " + ($result.StdErr -split "`r?`n" | Select-Object -First 1))
        continue
    }

    Assert-Condition "$container logs are readable" $true "docker exit 0"

    if ([string]::IsNullOrWhiteSpace($result.Text)) {
        Write-Host "  INFO  $container produced no log output" -ForegroundColor DarkGray
        continue
    }

    $leaked = @()
    foreach ($key in $secrets.Keys) {
        if ($result.Text.Contains($secrets[$key])) { $leaked += $key }
    }
    Assert-Condition "$container logs expose no secret value" ($leaked.Count -eq 0) `
    ($(if ($leaked) { 'leaked: ' + ($leaked -join ', ') } else { 'clean' }))

    Assert-Condition "$container logs contain no JWT" `
    (-not ($result.Text -match 'eyJ[A-Za-z0-9_-]{10,}\.'))
}

# -----------------------------------------------------------------------------
Write-Heading '5. Exported Keycloak configuration'

$realmJson = Get-Content (Join-Path $repoRoot 'infrastructure\docker\keycloak\import\realm-sl-dlrbvp.json') -Raw
$realmLeaks = @()
foreach ($key in $secrets.Keys) {
    if ($realmJson.Contains($secrets[$key])) { $realmLeaks += $key }
}
Assert-Condition 'realm import JSON contains no secret' ($realmLeaks.Count -eq 0) `
($(if ($realmLeaks) { 'leaked: ' + ($realmLeaks -join ', ') } else { 'clean' }))

Assert-Condition 'realm import JSON declares no client secret field' `
(-not ($realmJson -match '"secret"\s*:'))

Assert-Condition 'realm import JSON declares no user credentials' `
(-not ($realmJson -match '"credentials"\s*:'))

# -----------------------------------------------------------------------------
Write-Host ''
Write-Host ('=' * 62) -ForegroundColor DarkGray
if ($script:Failures.Count -eq 0) {
    Write-Host "SECRET AUDIT PASSED - all $script:Checks checks." -ForegroundColor Green
    exit 0
}
Write-Host "SECRET AUDIT FAILED - $($script:Failures.Count) of $script:Checks checks:" -ForegroundColor Red
foreach ($failure in $script:Failures) { Write-Host "  - $failure" -ForegroundColor Red }
exit 1
