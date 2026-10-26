<#
.SYNOPSIS
    Proves the .gitignore rules protecting environment files actually work.

.DESCRIPTION
    Corrective verification for PR1-M1. The Git foundation was reported complete
    when `.gitignore` existed but `git init` had never been run — so nothing was
    actually being ignored, because there was no repository to ignore it.

    This script proves the *rule* functions, not merely that a file is absent
    from the index:

      - `git check-ignore -v` shows which rule matched, and where
      - negation (`!.env.example`) is verified by behaviour, because
        `git check-ignore` exits 0 for a matched negation too, which would
        otherwise read as "ignored"
      - nested application env files are tested at the paths they would occupy
      - the index is inspected for secret-bearing content

.EXAMPLE
    pwsh -NoProfile -File ./infrastructure/scripts/git-ignore-audit.ps1
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Continue'
$repoRoot = Resolve-Path (Join-Path $PSScriptRoot '..\..')
Set-Location $repoRoot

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

function Invoke-Git {
    <#
    Runs git and returns stdout, stderr and the exit code separately.

    Git writes ordinary information to stderr, so merging the streams and
    treating any stderr output as an error produces false failures. The exit
    code is the authority.
    #>
    param([string[]] $Arguments)

    $stdoutFile = [System.IO.Path]::GetTempFileName()
    $stderrFile = [System.IO.Path]::GetTempFileName()
    try {
        $process = Start-Process -FilePath 'git' -ArgumentList $Arguments `
            -NoNewWindow -Wait -PassThru `
            -RedirectStandardOutput $stdoutFile -RedirectStandardError $stderrFile
        return [pscustomobject]@{
            ExitCode = $process.ExitCode
            StdOut   = (Get-Content $stdoutFile -Raw -ErrorAction SilentlyContinue)
            StdErr   = (Get-Content $stderrFile -Raw -ErrorAction SilentlyContinue)
        }
    }
    finally {
        Remove-Item $stdoutFile, $stderrFile -ErrorAction SilentlyContinue
    }
}

function Test-PathIgnored {
    <#
    True when git would ignore the path.

    `git check-ignore -q` exits 0 when a path is ignored and 1 when it is not.
    A negated pattern (`!.env.example`) still *matches*, so the verbose form
    would print a rule for a file that is deliberately NOT ignored. Only the
    quiet form's exit code answers the question correctly.
    #>
    param([string] $RelativePath)
    return (Invoke-Git @('check-ignore', '-q', '--no-index', $RelativePath)).ExitCode -eq 0
}

function Get-IgnoreRule {
    param([string] $RelativePath)
    $result = Invoke-Git @('check-ignore', '-v', '--no-index', $RelativePath)
    if ($result.StdOut) { return $result.StdOut.Trim() }
    return '(no rule matched)'
}

Write-Host ''
Write-Host 'SL-DLRBVP - Git ignore and staged-secret audit' -ForegroundColor White
Write-Host 'Corrective verification for the PR1-M1 Git foundation.' -ForegroundColor DarkGray

# -----------------------------------------------------------------------------
Write-Heading '1. Repository exists'

$isRepo = Invoke-Git @('rev-parse', '--is-inside-work-tree')
Assert-Condition 'workspace is a Git repository' `
($isRepo.ExitCode -eq 0 -and $isRepo.StdOut.Trim() -eq 'true') `
    'This was the M1 gap: .gitignore existed but no repository did.'

Assert-Condition '.gitignore is present' (Test-Path '.gitignore')
Assert-Condition '.gitattributes is present' (Test-Path '.gitattributes')

# -----------------------------------------------------------------------------
Write-Heading '2. Real environment files are ignored'

# Root .env, plus the paths nested application env files would occupy. These are
# checked whether or not the file exists, so the rule is verified before someone
# creates the file.
$mustBeIgnored = @(
    '.env',
    '.env.local',
    '.env.production',
    'apps/api/.env',
    'apps/web/.env',
    'apps/web/.env.local',
    'apps/mobile/.env',
    'packages/config/.env',
    'infrastructure/.env',
    'blockchain/.env'
)

foreach ($path in $mustBeIgnored) {
    $ignored = Test-PathIgnored $path
    Assert-Condition "ignored: $path" $ignored (Get-IgnoreRule $path)
}

# -----------------------------------------------------------------------------
Write-Heading '3. .env.example remains trackable'

$exampleIgnored = Test-PathIgnored '.env.example'
Assert-Condition '.env.example is NOT ignored' (-not $exampleIgnored) `
(Get-IgnoreRule '.env.example')

Assert-Condition '.env.example exists' (Test-Path '.env.example')

# Behavioural proof: git must be willing to add it.
$dryRun = Invoke-Git @('add', '--dry-run', '.env.example')
Assert-Condition '.env.example can be staged' ($dryRun.ExitCode -eq 0) `
$(if ($dryRun.StdErr) { "$($dryRun.StdErr)".Trim() } elseif ($dryRun.StdOut) { "$($dryRun.StdOut)".Trim() } else { 'already tracked and unchanged (no dry-run output)' })

# -----------------------------------------------------------------------------
Write-Heading '4. Other credential-bearing patterns are ignored'

$credentialPaths = @(
    'secrets/anything.txt',
    'server.key',
    'client.pem',
    'keystore.jks',
    'blockchain/network/crypto-config/ca.key',
    'blockchain/wallet/admin.id',
    # PR1-M7 Fabric development material, should it ever be copied out of its volume
    'blockchain/network/organizations/peerOrganizations/nla.sl-dlrbvp.local/users/User1@nla.sl-dlrbvp.local/msp/keystore/priv_sk',
    'blockchain/network/channel-artifacts/landchannel.block',
    'blockchain/network/landchannel.block'
)
foreach ($path in $credentialPaths) {
    Assert-Condition "ignored: $path" (Test-PathIgnored $path) (Get-IgnoreRule $path)
}

# Captured verification output. PR1-M2 found an E2E transcript (e2e-run.out)
# holding an ID token in the working tree; these patterns keep such captures out
# of Git even if someone writes them into the repository again.
$verificationOutputPaths = @(
    'e2e-run.out',
    'e2e-run.err',
    'apps/web/e2e-session.txt',
    'pytest-run.txt',
    'health.log',
    'tmp-cookie-probe.ps1',
    'tmp-scope-check.sh',
    'test-results/trace.json',
    'playwright-report/index.html'
)
foreach ($path in $verificationOutputPaths) {
    Assert-Condition "ignored (verification output): $path" (Test-PathIgnored $path) (Get-IgnoreRule $path)
}

# -----------------------------------------------------------------------------
Write-Heading '5. Nothing secret is staged or tracked'

$staged = Invoke-Git @('diff', '--cached', '--name-only')
$stagedFiles = @()
if ($staged.StdOut) {
    $stagedFiles = $staged.StdOut -split "`r?`n" | Where-Object { $_ }
}

$trackedResult = Invoke-Git @('ls-files')
$trackedFiles = @()
if ($trackedResult.StdOut) {
    $trackedFiles = $trackedResult.StdOut -split "`r?`n" | Where-Object { $_ }
}

$allIndexed = @($stagedFiles + $trackedFiles) | Select-Object -Unique

Assert-Condition '.env is not staged' ($allIndexed -notcontains '.env')

$indexedEnvFiles = $allIndexed | Where-Object {
    $_ -match '(^|/)\.env' -and $_ -notmatch '\.env\.example$'
}
Assert-Condition 'no real .env file is in the index' ($indexedEnvFiles.Count -eq 0) `
($(if ($indexedEnvFiles) { $indexedEnvFiles -join ', ' } else { 'none' }))

# Read the live secret values from .env and confirm none appear in any file git
# would track. The object-store config legitimately mirrors the S3 credentials
# and is a documented development-only exception.
$secretKeys = @(
    'POSTGRES_PASSWORD', 'KEYCLOAK_ADMIN_PASSWORD', 'KEYCLOAK_WEB_CLIENT_SECRET',
    'KEYCLOAK_TEST_CLIENT_SECRET', 'KEYCLOAK_DEMO_USER_PASSWORD', 'WEB_SESSION_SECRET',
    'S3_SECRET_KEY', 'KEYCLOAK_ADMIN_SERVICE_CLIENT_SECRET'
)
$secrets = @{}
if (Test-Path '.env') {
    foreach ($line in Get-Content '.env') {
        if ($line -match '^\s*#' -or $line -notmatch '=') { continue }
        $parts = $line -split '=', 2
        if ($secretKeys -contains $parts[0].Trim() -and $parts[1].Trim()) {
            $secrets[$parts[0].Trim()] = $parts[1].Trim()
        }
    }
}

# Candidate files = everything git would consider, i.e. not ignored.
$candidates = Invoke-Git @('ls-files', '--cached', '--others', '--exclude-standard')
$candidateFiles = @()
if ($candidates.StdOut) {
    $candidateFiles = $candidates.StdOut -split "`r?`n" | Where-Object { $_ -and (Test-Path $_) }
}
Write-Host ("        $($candidateFiles.Count) trackable file(s) scanned") -ForegroundColor DarkGray

# A value that announces itself as a placeholder is expected to appear in
# .env.example — that is the point of the template. What must never appear in a
# trackable file is a value that looks like a real, reusable secret.
$placeholderPattern = 'change[-_ ]?me|placeholder|example|replace[-_ ]?me|your[-_ ]'
$stillPlaceholder = @()

foreach ($key in $secrets.Keys) {
    $value = $secrets[$key]

    if ($value -match $placeholderPattern) {
        # Not a secret worth protecting, and its presence in the template is
        # correct. Recorded so the developer knows it has not been changed.
        $stillPlaceholder += $key
        continue
    }

    $hits = @()
    foreach ($file in $candidateFiles) {
        if ($file -match '\.(png|jpg|jpeg|gif|webp|ico|pdf|ttf|otf|woff2?|jar|keystore|block)$') { continue }
        $match = Select-String -Path $file -Pattern ([regex]::Escape($value)) -SimpleMatch -List -ErrorAction SilentlyContinue
        if ($match) { $hits += $file }
    }
    # Documented exception: the dev object-store config must match .env.
    $unexpected = $hits | Where-Object { $_ -notmatch 'objectstore/s3-config\.json$' }
    Assert-Condition "no trackable file contains the real $key value" ($unexpected.Count -eq 0) `
    ($(if ($unexpected) { 'found in: ' + ($unexpected -join ', ') } else { 'clean' }))
}

if ($stillPlaceholder.Count -gt 0) {
    Write-Host ''
    Write-Host '  INFO  the following .env values are still the shipped placeholders:' -ForegroundColor DarkYellow
    foreach ($key in ($stillPlaceholder | Sort-Object)) {
        Write-Host "          $key" -ForegroundColor DarkGray
    }
    Write-Host '        Expected on a fresh checkout, and harmless for a local' -ForegroundColor DarkGray
    Write-Host '        synthetic-data prototype. Change them before any shared' -ForegroundColor DarkGray
    Write-Host '        or long-lived environment.' -ForegroundColor DarkGray
}

# Whatever the values are, the template itself must never contain a
# non-placeholder secret.
$exampleText = Get-Content '.env.example' -Raw
$templateLeaks = @()
foreach ($key in $secrets.Keys) {
    $value = $secrets[$key]
    if ($value -notmatch $placeholderPattern -and $exampleText.Contains($value)) {
        $templateLeaks += $key
    }
}
Assert-Condition '.env.example contains no real secret value' ($templateLeaks.Count -eq 0) `
($(if ($templateLeaks) { 'leaked: ' + ($templateLeaks -join ', ') } else { 'placeholders only' }))

# -----------------------------------------------------------------------------
Write-Heading '6. Ignore rules are actually taking effect at runtime'

$ignoredListing = Invoke-Git @('status', '--porcelain', '--ignored')
$ignoredEntries = @()
if ($ignoredListing.StdOut) {
    $ignoredEntries = $ignoredListing.StdOut -split "`r?`n" |
    Where-Object { $_ -match '^!!' } |
    ForEach-Object { $_.Substring(3).Trim() }
}

$envIsListedIgnored = $ignoredEntries | Where-Object { $_ -eq '.env' -or $_ -like '.env*' }
Assert-Condition 'git status reports .env as ignored' `
([bool]$envIsListedIgnored) `
    'Confirms the rule is applied in practice, not just matched in isolation.'

$nodeModulesIgnored = $ignoredEntries | Where-Object { $_ -like 'node_modules*' }
Assert-Condition 'git status reports node_modules as ignored' ([bool]$nodeModulesIgnored)

$untracked = Invoke-Git @('status', '--porcelain')
$untrackedFiles = @()
if ($untracked.StdOut) {
    $untrackedFiles = $untracked.StdOut -split "`r?`n" | Where-Object { $_ } | ForEach-Object { $_.Substring(3).Trim() }
}
Assert-Condition '.env does not appear as an untracked file' `
($untrackedFiles -notcontains '.env') `
    'An ignored file must not be offered for staging.'

# -----------------------------------------------------------------------------
Write-Host ''
Write-Host ('=' * 62) -ForegroundColor DarkGray
if ($script:Failures.Count -eq 0) {
    Write-Host "GIT IGNORE AUDIT PASSED - all $script:Checks checks." -ForegroundColor Green
    exit 0
}
Write-Host "GIT IGNORE AUDIT FAILED - $($script:Failures.Count) of $script:Checks checks:" -ForegroundColor Red
foreach ($failure in $script:Failures) { Write-Host "  - $failure" -ForegroundColor Red }
exit 1
