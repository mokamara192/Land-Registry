<#
.SYNOPSIS
    End-to-end verification of the PR1-M6 officer review portal.

.DESCRIPTION
    Drives the running Next.js portal exactly as a browser would (real OIDC
    login, cookie jar, same-origin HTML form POSTs) against the real API,
    PostGIS and Keycloak. Nothing is mocked and no backend behaviour is faked.

    Setup steps that are NOT under test here (a citizen submitting, a surveyor
    capturing) use the API directly with synthetic users through the prototype
    test-harness client. Every OFFICER decision goes through the portal, and so
    does PR2-M3 technical QA (start + approve as the WAU QA surveyor, through the
    /survey-qa portal forms; the capturing surveyor is refused).

    Verified:
      - the review queue renders and filters (seeded APP-2026-9960xx cases)
      - start review, survey assignment, survey acceptance and registration
        approval through the portal forms, each re-authorised by the API
      - the approved case shows a PROTOTYPE registered parcel with a single
        whole-share initial interest
      - PR1-M7: the parcel is anchored on the REAL development Fabric network
        (real tx ID + block), verification through the portal reports MATCH,
        a repeated request is an idempotent replay, the citizen sees only a plain
        label, and a citizen is refused the ledger API
      - replaying a decision form (same idempotency key) is harmless
      - a stale form is refused with a version conflict
      - a cross-site form POST is refused before reaching the API (CSRF)
      - a registration rejection without a reason is refused; with one it
        succeeds and creates no parcel
      - the seeded overlap case F is refused by the registration-time PostGIS
        check (parcel_conflict) and stays SURVEY_ACCEPTED
      - district_admin can view but the API refuses its approval attempt
      - a citizen is refused the officer area
      - no rendered page carries a JWT

    The script writes new synthetic cases to the development database each run
    (API test strip, server-confirmed CLEAR locations). It never prints tokens.

    PROTOTYPE: synthetic accounts and data against a prototype realm.

.EXAMPLE
    powershell.exe -NoProfile -File ./infrastructure/scripts/web-officer-e2e.ps1
#>
[CmdletBinding()]
param(
    [string] $WebBaseUrl = 'http://localhost:3000',
    [string] $ApiBaseUrl = 'http://localhost:8000',
    [string] $KeycloakBaseUrl = 'http://localhost:8080',
    [string] $Realm = 'sl-dlrbvp',
    [string] $OfficerUser = 'fatmata.officer',
    [string] $DistrictUser = 'saidu.district',
    [string] $CitizenUser = 'aminata.citizen',
    [string] $SurveyorUser = 'musa.surveyor',
    # PR2-M3: a synthetic QA surveyor holding the QA grants (never the capturing surveyor).
    [string] $QaSurveyorUser = 'surveyor.wau',
    # PR1-M8: certificate revocation is a national-administrator control.
    [string] $AdminUser = 'admin.national',
    # Optional: when a form is not found, save the page HTML here (outside the repo).
    [string] $DumpDir = ''
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Net.Http

function Read-EnvValue([string] $Name) {
    $value = [Environment]::GetEnvironmentVariable($Name)
    if ($value) { return $value }
    $line = Select-String -Path (Join-Path $PSScriptRoot '..\..\.env') -Pattern "^$Name=" -ErrorAction SilentlyContinue
    if ($line) { return ($line.Line -split '=', 2)[1].Trim() }
    return $null
}

$Password = Read-EnvValue 'KEYCLOAK_DEMO_USER_PASSWORD'
$TestClientId = Read-EnvValue 'KEYCLOAK_TEST_CLIENT_ID'
if (-not $TestClientId) { $TestClientId = 'sl-dlrbvp-test-harness' }
$TestClientSecret = Read-EnvValue 'KEYCLOAK_TEST_CLIENT_SECRET'
if (-not $Password -or -not $TestClientSecret) {
    Write-Host 'FAIL: synthetic user password or test-harness secret is not configured.' -ForegroundColor Red
    exit 1
}

$script:Checks = 0
$script:Failures = @()

function Assert-Condition {
    param([string] $Name, [bool] $Condition, [string] $Detail = '')
    $script:Checks++
    if ($Condition) {
        Write-Host ('  PASS  ' + $Name) -ForegroundColor Green
    }
    else {
        Write-Host ('  FAIL  ' + $Name) -ForegroundColor Red
        $script:Failures += $Name
    }
    if ($Detail) { Write-Host ('        ' + $Detail) -ForegroundColor DarkGray }
}

function Write-Heading([string] $Text) {
    Write-Host ''
    Write-Host $Text -ForegroundColor Cyan
    Write-Host ('-' * $Text.Length) -ForegroundColor DarkGray
}

# ---------------------------------------------------------------------------
# Browser-like session with a self-managed cookie jar keyed by origin. Same
# reasoning as web-auth-e2e.ps1: CookieContainer drops Secure cookies over
# http://localhost, which browsers accept for a loopback origin.
# ---------------------------------------------------------------------------
function New-Session {
    $handler = New-Object System.Net.Http.HttpClientHandler
    $handler.AllowAutoRedirect = $false
    $handler.UseCookies = $false
    $client = New-Object System.Net.Http.HttpClient($handler)
    $client.Timeout = [TimeSpan]::FromSeconds(90)
    return [pscustomobject]@{ Client = $client; Cookies = @{} }
}

function Get-Origin([string] $Url) { return ([Uri]$Url).GetLeftPart([System.UriPartial]::Authority) }

function Update-Jar($Session, $Response, [string] $Url) {
    $values = $null
    if (-not $Response.Headers.TryGetValues('Set-Cookie', [ref]$values)) { return }
    $origin = Get-Origin $Url
    foreach ($raw in $values) {
        $pair = ($raw -split ';')[0]
        $eq = $pair.IndexOf('=')
        if ($eq -lt 1) { continue }
        $name = $pair.Substring(0, $eq).Trim()
        $value = $pair.Substring($eq + 1).Trim()
        $key = "$origin|$name"
        if (-not $value -or $raw -match '(?i)max-age=0' -or $raw -match '(?i)expires=Thu, 01 Jan 1970') {
            $Session.Cookies.Remove($key)
        }
        else { $Session.Cookies[$key] = $value }
    }
}

function Get-CookieHeader($Session, [string] $Url) {
    $origin = Get-Origin $Url
    $parts = @()
    foreach ($key in $Session.Cookies.Keys) {
        $split = $key.Split('|', 2)
        if ($split[0] -eq $origin) { $parts += ($split[1] + '=' + $Session.Cookies[$key]) }
    }
    return ($parts -join '; ')
}

function Send($Session, [string] $Method, [string] $Url, $Content = $null, [hashtable] $Headers = @{}) {
    $request = New-Object System.Net.Http.HttpRequestMessage((New-Object System.Net.Http.HttpMethod($Method)), $Url)
    if ($null -ne $Content) { $request.Content = $Content }
    $cookie = Get-CookieHeader $Session $Url
    if ($cookie) { $null = $request.Headers.TryAddWithoutValidation('Cookie', $cookie) }
    foreach ($name in $Headers.Keys) { $null = $request.Headers.TryAddWithoutValidation($name, [string]$Headers[$name]) }
    $response = $Session.Client.SendAsync($request).GetAwaiter().GetResult()
    Update-Jar $Session $response $Url
    $body = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
    $location = $null
    if ($response.Headers.Location) {
        $loc = $response.Headers.Location.ToString()
        if ($loc -match '^https?://') { $location = $loc } else { $location = (New-Object Uri([Uri]$Url, $loc)).ToString() }
    }
    return [pscustomobject]@{ Status = [int]$response.StatusCode; Body = $body; Location = $location }
}

function Form-Content([hashtable] $Fields) {
    $encoded = @()
    foreach ($key in $Fields.Keys) {
        $encoded += ([Uri]::EscapeDataString($key) + '=' + [Uri]::EscapeDataString([string]$Fields[$key]))
    }
    $content = New-Object System.Net.Http.StringContent(($encoded -join '&'))
    $content.Headers.ContentType = New-Object System.Net.Http.Headers.MediaTypeHeaderValue('application/x-www-form-urlencoded')
    return $content
}

function Login-Portal([string] $Username, [string] $RedirectTo) {
    $session = New-Session
    $start = Send $session 'GET' "$WebBaseUrl/api/auth/login?redirectTo=$([uri]::EscapeDataString($RedirectTo))"
    if ($start.Status -notin 302, 303, 307) { return $null }
    $page = Send $session 'GET' $start.Location
    $match = [regex]::Match($page.Body, 'action="(?<a>[^"]+)"')
    if (-not $match.Success) { return $null }
    $action = [System.Net.WebUtility]::HtmlDecode($match.Groups['a'].Value)
    $submit = Send $session 'POST' $action (Form-Content @{ username = $Username; password = $Password; credentialId = '' })
    if ($submit.Status -notin 302, 303) { return $null }
    $callback = Send $session 'GET' $submit.Location
    if ($callback.Status -notin 302, 303, 307) { return $null }
    return $session
}

# Officer form POST, as the browser would send it (same-origin).
function Post-Form($Session, [string] $Path, [hashtable] $Fields, [string] $Origin = $WebBaseUrl) {
    return Send $Session 'POST' "$WebBaseUrl$Path" (Form-Content $Fields) @{ Origin = $Origin }
}

function Get-Outcome($Response) {
    if (-not $Response.Location) { return "status=$($Response.Status)" }
    $query = ([Uri]$Response.Location).Query
    if ($query -match '[?&]result=([a-z_]+)') { return "result=$($matches[1])" }
    if ($query -match '[?&]error=([a-z_0-9]+)') { return "error=$($matches[1])" }
    return "location=$($Response.Location)"
}

# Hidden inputs of the form whose `action` hidden field equals $Action.
function Get-FormFields([string] $Html, [string] $Action) {
    # Attribute order is React's choice (it renders action before method), so match either.
    foreach ($form in [regex]::Matches($Html, '(?s)<form\b[^>]*\bmethod="post"[^>]*>.*?</form>')) {
        if ($form.Value -notmatch ('name="action" value="' + $Action + '"')) { continue }
        $fields = @{}
        # Not `$input`: that is a PowerShell automatic variable.
        foreach ($hidden in [regex]::Matches($form.Value, '<input type="hidden" name="(?<n>[^"]+)" value="(?<v>[^"]*)"')) {
            $fields[$hidden.Groups['n'].Value] = [System.Net.WebUtility]::HtmlDecode($hidden.Groups['v'].Value)
        }
        return $fields
    }
    if ($DumpDir) {
        $file = Join-Path $DumpDir ("missing-form-$Action-" + [guid]::NewGuid().ToString('N').Substring(0, 8) + '.html')
        Set-Content -Path $file -Value $Html -Encoding UTF8
        Write-Host "        page saved to $file" -ForegroundColor DarkGray
    }
    return $null
}

# ---------------------------------------------------------------------------
# API setup helpers (synthetic users via the prototype test-harness client).
# Tokens are held in memory only and never written to output.
# ---------------------------------------------------------------------------
$api = New-Object System.Net.Http.HttpClient
$api.Timeout = [TimeSpan]::FromSeconds(60)

function Get-Token([string] $Username) {
    $body = Form-Content @{
        grant_type = 'password'; client_id = $TestClientId; client_secret = $TestClientSecret
        username = $Username; password = $Password; scope = 'openid'
    }
    $response = $api.PostAsync("$KeycloakBaseUrl/realms/$Realm/protocol/openid-connect/token", $body).GetAwaiter().GetResult()
    if (-not $response.IsSuccessStatusCode) { throw "token request failed for $Username ($([int]$response.StatusCode))" }
    return ($response.Content.ReadAsStringAsync().GetAwaiter().GetResult() | ConvertFrom-Json).access_token
}

function Api([string] $Token, [string] $Method, [string] $Path, $Json = $null, [hashtable] $Headers = @{}, $Content = $null) {
    $request = New-Object System.Net.Http.HttpRequestMessage((New-Object System.Net.Http.HttpMethod($Method)), "$ApiBaseUrl$Path")
    $null = $request.Headers.TryAddWithoutValidation('Authorization', "Bearer $Token")
    foreach ($name in $Headers.Keys) { $null = $request.Headers.TryAddWithoutValidation($name, [string]$Headers[$name]) }
    if ($null -ne $Json) {
        $request.Content = New-Object System.Net.Http.StringContent(($Json | ConvertTo-Json -Depth 10 -Compress), [Text.Encoding]::UTF8, 'application/json')
    }
    elseif ($null -ne $Content) { $request.Content = $Content }
    $response = $api.SendAsync($request).GetAwaiter().GetResult()
    $text = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
    $parsed = $null
    if ($text) { try { $parsed = $text | ConvertFrom-Json } catch { $parsed = $null } }
    return [pscustomobject]@{ Status = [int]$response.StatusCode; Data = $parsed; Raw = $text }
}

function New-SubmittedApplication([string] $CitizenToken) {
    $created = Api $CitizenToken 'POST' '/api/v1/applications'
    if ($created.Status -ne 201) { throw "create draft failed ($($created.Status))" }
    $id = $created.Data.id
    $saved = Api $CitizenToken 'PATCH' "/api/v1/applications/$id" @{
        expectedVersion = $created.Data.version; applicantName = 'Synthetic Web E2E Applicant'
        contactEmail = 'web-e2e@example.invalid'; contactPhone = '+232 77 000 333'
        districtCode = 'WAU'; communityCode = 'SYN-WAU-01'
        propertyDescription = 'Synthetic land for the M6 web officer end-to-end check.'
        approximateLocation = 'Synthetic location; not a cadastral survey.'
        proposedLandUse = 'RESIDENTIAL'; proposedTenureType = 'FREEHOLD'
        acquisitionBasis = 'Synthetic prototype claim. LEGAL VALIDATION REQUIRED.'
    }
    if ($saved.Status -ne 200) { throw "save draft failed ($($saved.Status))" }
    $multipart = New-Object System.Net.Http.MultipartFormDataContent
    $multipart.Add((New-Object System.Net.Http.StringContent('PROOF_OF_CLAIM')), 'documentType')
    $multipart.Add((New-Object System.Net.Http.StringContent([string]$saved.Data.version)), 'expectedVersion')
    $pdf = New-Object System.Net.Http.ByteArrayContent(, [Text.Encoding]::ASCII.GetBytes("%PDF-1.7`n1 0 obj<<>>endobj`ntrailer<<>>`n%%EOF`n"))
    $pdf.Headers.ContentType = New-Object System.Net.Http.Headers.MediaTypeHeaderValue('application/pdf')
    $multipart.Add($pdf, 'file', 'synthetic-claim.pdf')
    $uploaded = Api $CitizenToken 'POST' "/api/v1/applications/$id/documents" -Content $multipart
    if ($uploaded.Status -ne 201) { throw "document upload failed ($($uploaded.Status))" }
    $submitted = Api $CitizenToken 'POST' "/api/v1/applications/$id/submit" @{ expectedVersion = $uploaded.Data.applicationVersion } @{ 'Idempotency-Key' = "web-e2e-submit-$([guid]::NewGuid())" }
    if ($submitted.Status -ne 200) { throw "submit failed ($($submitted.Status))" }
    return $submitted.Data
}

function Get-ClearSquare([string] $Token) {
    $rng = New-Object System.Random
    for ($i = 0; $i -lt 20; $i++) {
        $lon = [math]::Round(-13.290 + $rng.NextDouble() * 0.04, 7)
        $lat = [math]::Round(8.390 + $rng.NextDouble() * 0.05, 7)
        $s = 0.0002
        $ring = @(@($lon, $lat), @([math]::Round($lon + $s, 7), $lat), @([math]::Round($lon + $s, 7), [math]::Round($lat + $s, 7)), @($lon, [math]::Round($lat + $s, 7)), @($lon, $lat))
        $geometry = @{ type = 'Polygon'; coordinates = @(, $ring) }
        $check = Api $Token 'POST' '/api/v1/gis/validate' @{ geometry = $geometry }
        if ($check.Status -eq 200 -and $check.Data.geometryValid -and $check.Data.spatialStatus -eq 'CLEAR') { return $ring }
    }
    throw 'no CLEAR test square found'
}

function Submit-Survey([string] $SurveyorToken, [string] $SurveyId, $Ring) {
    $now = (Get-Date).ToUniversalTime().ToString('o')
    $points = @()
    for ($i = 0; $i -lt 4; $i++) {
        $points += @{ clientPointUuid = [string][guid]::NewGuid(); sequence = $i + 1; latitude = $Ring[$i][1]; longitude = $Ring[$i][0]; horizontalAccuracyM = 3.0; capturedAt = $now; source = 'DEVICE_GNSS' }
    }
    $synced = Api $SurveyorToken 'POST' "/api/v1/surveys/$SurveyId/sync" @{ expectedVersion = 1; points = $points } @{ 'Idempotency-Key' = "web-e2e-sync-$([guid]::NewGuid())" }
    if ($synced.Status -ne 200) { throw "survey sync failed ($($synced.Status))" }
    $submitted = Api $SurveyorToken 'POST' "/api/v1/surveys/$SurveyId/submit" @{ expectedVersion = $synced.Data.version } @{ 'Idempotency-Key' = "web-e2e-ssub-$([guid]::NewGuid())" }
    if ($submitted.Status -ne 200) { throw "survey submit failed ($($submitted.Status))" }
}

function Has-Jwt([string] $Html) { return ($Html -match 'eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}') }

Write-Host ''
Write-Host 'SL-DLRBVP - PR1-M6/M7 officer portal end-to-end (review, registration, ledger)' -ForegroundColor White
Write-Host 'PROTOTYPE: synthetic accounts and data. Registered parcels are not legal titles.' -ForegroundColor DarkYellow

$citizenToken = Get-Token $CitizenUser
$surveyorToken = Get-Token $SurveyorUser
$officerToken = Get-Token $OfficerUser
$surveyorSubject = (Api $surveyorToken 'GET' '/api/v1/me').Data.subject

# -----------------------------------------------------------------------------
Write-Heading '1. Officer signs in and opens the review queue'
$officer = Login-Portal $OfficerUser '/officer/queue'
Assert-Condition 'officer portal login completes' ($null -ne $officer)
if ($null -eq $officer) { Write-Host 'Cannot continue without a session.' -ForegroundColor Red; exit 1 }

$landing = Send $officer 'GET' "$WebBaseUrl/officer"
Assert-Condition 'officer landing keeps the server authorisation check' `
($landing.Status -eq 200 -and $landing.Body -like '*Server authorisation check*' -and $landing.Body -notlike '*The API refused*')
Assert-Condition 'officer landing links to the review queue' ($landing.Body -like '*/officer/queue*')

$queue = Send $officer 'GET' "$WebBaseUrl/officer/queue?reference=APP-2026-9960"
Assert-Condition 'review queue renders' ($queue.Status -eq 200 -and $queue.Body -like '*Review queue*') "status=$($queue.Status)"
$seeded = [regex]::Matches($queue.Body, 'APP-2026-9960\d\d').Count
Assert-Condition 'reference filter shows the seeded M6 cases' ($seeded -ge 6) "seeded references rendered: $seeded"
Assert-Condition 'queue HTML carries no JWT' (-not (Has-Jwt $queue.Body))

try {
# -----------------------------------------------------------------------------
Write-Heading '2. Full officer workflow through the portal forms'
$app = New-SubmittedApplication $citizenToken
$appPath = "/officer/applications/$($app.id)"
$page = Send $officer 'GET' "$WebBaseUrl$appPath"
Assert-Condition 'application review page renders' ($page.Status -eq 200 -and $page.Body -like "*$($app.referenceNo)*")
$start = Get-FormFields $page.Body 'START_REVIEW'
Assert-Condition 'start-review form is offered for a SUBMITTED case' ($null -ne $start)

$crossSite = Post-Form $officer "$appPath/actions" $start 'https://attacker.example'
Assert-Condition 'cross-site form POST is refused (CSRF)' ($crossSite.Status -eq 403) "status=$($crossSite.Status)"

$started = Post-Form $officer "$appPath/actions" $start
Assert-Condition 'start review succeeds through the portal' ((Get-Outcome $started) -eq 'result=review_started') (Get-Outcome $started)
$staleStart = Post-Form $officer "$appPath/actions" $start
Assert-Condition 'replaying the old start-review form is refused by state/version' ((Get-Outcome $staleStart) -like 'error=*') (Get-Outcome $staleStart)

$page = Send $officer 'GET' "$WebBaseUrl$appPath"
$assign = Get-FormFields $page.Body 'ASSIGN_SURVEY'
Assert-Condition 'survey assignment form is offered under review' ($null -ne $assign)
$assign['assignedSurveyorSubject'] = $surveyorSubject
$assign['captureMethod'] = 'GNSS_HANDHELD'
$assigned = Post-Form $officer "$appPath/actions" $assign
Assert-Condition 'survey assignment succeeds through the portal' ((Get-Outcome $assigned) -eq 'result=survey_assigned') (Get-Outcome $assigned)

$detail = Api $officerToken 'GET' "/api/v1/officer/applications/$($app.id)"
$surveyId = @($detail.Data.surveys)[0].id
$again = Get-FormFields (Send $officer 'GET' "$WebBaseUrl$appPath").Body 'ASSIGN_SURVEY'
if ($null -ne $again) {
    $again['assignedSurveyorSubject'] = $surveyorSubject
    $again['captureMethod'] = 'GNSS_HANDHELD'
    $second = Post-Form $officer "$appPath/actions" $again
    Assert-Condition 'a second open survey is refused (assignment guard)' ((Get-Outcome $second) -eq 'error=survey_already_assigned') (Get-Outcome $second)
}

Submit-Survey $surveyorToken $surveyId (Get-ClearSquare $officerToken)

# PR2-M3: before technical QA the portal must not offer registry acceptance.
$preQa = Send $officer 'GET' "$WebBaseUrl/officer/surveys/$surveyId"
Assert-Condition 'accept form is withheld until technical QA approves the survey' ($preQa.Status -eq 200 -and $null -eq (Get-FormFields $preQa.Body 'ACCEPT_SURVEY'))

# PR2-M3: technical QA through the portal forms, as the WAU QA surveyor (never the capturer).
# The API and the database enforce the QA grant, the jurisdiction and SoD-2; the portal
# only renders the forms the server lists.
Write-Heading '2a. Technical QA through the portal (QA surveyor)'
$qaPortal = Login-Portal $QaSurveyorUser '/survey-qa'
Assert-Condition 'QA surveyor portal login completes' ($null -ne $qaPortal)
if ($null -eq $qaPortal) { throw 'QA surveyor portal login failed' }
$qaQueue = Send $qaPortal 'GET' "$WebBaseUrl/survey-qa"
Assert-Condition 'the QA queue renders for the QA surveyor' ($qaQueue.Status -eq 200 -and $qaQueue.Body -like '*Technical survey QA*') "status=$($qaQueue.Status)"
$qaPath = "/survey-qa/surveys/$surveyId"
$qaPage = Send $qaPortal 'GET' "$WebBaseUrl$qaPath"
Assert-Condition 'the QA page renders the server QA checks' ($qaPage.Status -eq 200 -and $qaPage.Body -like '*QA checks (server-computed)*') "status=$($qaPage.Status)"
Assert-Condition 'the QA page never offers registry acceptance' ($null -eq (Get-FormFields $qaPage.Body 'ACCEPT_SURVEY'))
$startQa = Get-FormFields $qaPage.Body 'START_QA'
Assert-Condition 'the start-QA form is offered for a submitted survey' ($null -ne $startQa)
$crossSiteQa = Post-Form $qaPortal "$qaPath/actions" $startQa 'https://attacker.example'
Assert-Condition 'a cross-site QA form post is refused' ($crossSiteQa.Status -eq 403) "status=$($crossSiteQa.Status)"
$startedQa = Post-Form $qaPortal "$qaPath/actions" $startQa
Assert-Condition 'technical QA starts through the portal' ((Get-Outcome $startedQa) -eq 'result=qa_started') (Get-Outcome $startedQa)
$qaPage = Send $qaPortal 'GET' "$WebBaseUrl$qaPath"
$approveQa = Get-FormFields $qaPage.Body 'APPROVE_QA'
Assert-Condition 'the approve-QA form is offered during QA review' ($null -ne $approveQa)
$approvedQa = Post-Form $qaPortal "$qaPath/actions" $approveQa
Assert-Condition 'technical QA approval succeeds through the portal' ((Get-Outcome $approvedQa) -eq 'result=qa_approved') (Get-Outcome $approvedQa)
$replayedQa = Post-Form $qaPortal "$qaPath/actions" $approveQa
Assert-Condition 'replaying the QA approval form is an idempotent replay' ((Get-Outcome $replayedQa) -eq 'result=qa_approved') (Get-Outcome $replayedQa)
$qaDone = Send $qaPortal 'GET' "$WebBaseUrl$qaPath"
Assert-Condition 'the QA history shows the approval and no further QA form is offered' `
($qaDone.Status -eq 200 -and $qaDone.Body -like '*QA history*' -and $null -eq (Get-FormFields $qaDone.Body 'APPROVE_QA') -and $null -eq (Get-FormFields $qaDone.Body 'START_QA'))
Assert-Condition 'QA pages carry no access token' (-not (Has-Jwt $qaDone.Body))
$qaOfficerQueue = Send $qaPortal 'GET' "$WebBaseUrl/officer/queue"
Assert-Condition 'the QA surveyor is refused the officer review queue' `
($qaOfficerQueue.Status -in 302, 303, 307 -and $qaOfficerQueue.Location -like '*not-authorised*') "status=$($qaOfficerQueue.Status)"
$capturer = Login-Portal $SurveyorUser '/survey-qa'
if ($null -ne $capturer) {
    $capturerQa = Send $capturer 'GET' "$WebBaseUrl$qaPath"
    Assert-Condition 'the capturing surveyor (no QA grant) is refused the QA page' `
    ($capturerQa.Status -in 302, 303, 307 -and $capturerQa.Location -like '*not-authorised*') "status=$($capturerQa.Status)"
    $forgedQa = Post-Form $capturer "$qaPath/actions" @{ action = 'APPROVE_QA'; expectedSurveyVersion = $approveQa['expectedSurveyVersion']; idempotencyKey = "web-$([guid]::NewGuid())" }
    Assert-Condition 'the API refuses a forged QA approval by the capturing surveyor' ((Get-Outcome $forgedQa) -eq 'error=forbidden') (Get-Outcome $forgedQa)
}
else { Assert-Condition 'capturing surveyor portal login completes' $false }

$surveyPath = "/officer/surveys/$surveyId"
$surveyPage = Send $officer 'GET' "$WebBaseUrl$surveyPath"
Assert-Condition 'survey review page renders with the server validation' `
($surveyPage.Status -eq 200 -and $surveyPage.Body -like '*Server validation (PostGIS, authoritative)*')
Assert-Condition 'survey page draws the boundary map' ($surveyPage.Body -like '*<svg*role="img"*')
$acceptForm = Get-FormFields $surveyPage.Body 'ACCEPT_SURVEY'
Assert-Condition 'accept form is offered for a submitted survey' ($null -ne $acceptForm)

$noKey = $acceptForm.Clone(); $noKey.Remove('idempotencyKey')
$missingKey = Post-Form $officer "$surveyPath/actions" $noKey
Assert-Condition 'a decision without an idempotency key is refused' ((Get-Outcome $missingKey) -eq 'error=idempotency_key_required') (Get-Outcome $missingKey)

$accepted = Post-Form $officer "$surveyPath/actions" $acceptForm
Assert-Condition 'survey acceptance succeeds through the portal' ((Get-Outcome $accepted) -eq 'result=survey_accepted') (Get-Outcome $accepted)
$replayed = Post-Form $officer "$surveyPath/actions" $acceptForm
Assert-Condition 'replaying the same accept form is an idempotent replay' ((Get-Outcome $replayed) -eq 'result=survey_accepted') (Get-Outcome $replayed)
$otherKey = $acceptForm.Clone(); $otherKey['idempotencyKey'] = "web-$([guid]::NewGuid())"
$decidedAgain = Post-Form $officer "$surveyPath/actions" $otherKey
Assert-Condition 'a second decision with a new key is refused' ((Get-Outcome $decidedAgain) -like 'error=*') (Get-Outcome $decidedAgain)

$page = Send $officer 'GET' "$WebBaseUrl$appPath"
$approve = Get-FormFields $page.Body 'APPROVE_REGISTRATION'
Assert-Condition 'approve form is offered once the survey is accepted' ($null -ne $approve)
$stale = $approve.Clone(); $stale['expectedVersion'] = '1'; $stale['idempotencyKey'] = "web-$([guid]::NewGuid())"; $stale['interestType'] = 'FREEHOLD_SOLE'
$staleOutcome = Post-Form $officer "$appPath/actions" $stale
Assert-Condition 'a stale approval form is refused (version conflict)' ((Get-Outcome $staleOutcome) -eq 'error=review_version_conflict') (Get-Outcome $staleOutcome)

$approve['interestType'] = 'FREEHOLD_SOLE'
$approved = Post-Form $officer "$appPath/actions" $approve
Assert-Condition 'registration approval succeeds through the portal' ((Get-Outcome $approved) -eq 'result=registration_approved') (Get-Outcome $approved)

$final = Api $officerToken 'GET' "/api/v1/officer/applications/$($app.id)"
Assert-Condition 'the case is REGISTERED with a linked parcel' ($final.Data.status -eq 'REGISTERED' -and $final.Data.registeredParcelId) "status=$($final.Data.status)"
if ($final.Data.registeredParcelId) {
    $parcelPage = Send $officer 'GET' "$WebBaseUrl/officer/parcels/$($final.Data.registeredParcelId)"
    # PR1-M7: registration never waits for the ledger, so the page may already show
    # PENDING or ANCHORED (the worker runs every few seconds). The page must state
    # the prototype disclaimer and carry the ledger integrity card.
    Assert-Condition 'parcel page states PROTOTYPE and shows the ledger integrity record' `
    ($parcelPage.Status -eq 200 -and $parcelPage.Body -like '*PROTOTYPE*NOT A LEGALLY BINDING LAND TITLE*' -and $parcelPage.Body -like '*Ledger integrity record*')
    Assert-Condition 'parcel page shows one whole-share initial interest' ($parcelPage.Body -like '*1/1*' -and $parcelPage.Body -like '*INITIAL_REGISTRATION*')
    Assert-Condition 'parcel HTML carries no JWT' (-not (Has-Jwt $parcelPage.Body))

    # -------------------------------------------------------------------------
    Write-Heading '2a. PR1-M7 ledger integrity record (real development Fabric network)'
    $parcelId = $final.Data.registeredParcelId
    $ledgerApi = Api $officerToken 'GET' "/api/v1/parcels/$parcelId/ledger"
    Assert-Condition 'ledger status API answers for the officer' ($ledgerApi.Status -eq 200) "status=$($ledgerApi.Status)"
    $ledgerState = if ($ledgerApi.Status -eq 200) { $ledgerApi.Data.ledgerStatus } else { $null }
    Assert-Condition 'a newly registered parcel has a real ledger state' ($ledgerState -in @('NOT_ANCHORED', 'PENDING', 'SUBMITTED', 'ANCHORED', 'FAILED_RETRYABLE')) "ledgerStatus=$ledgerState"
    if ($ledgerState -ne 'ANCHORED') {
        $ledgerAction = if ($ledgerState -like 'FAILED*') { 'RETRY_ANCHOR' } else { 'REQUEST_ANCHOR' }
        $requested = Post-Form $officer "/officer/parcels/$parcelId/ledger" @{ action = $ledgerAction }
        Assert-Condition 'officer can request the integrity record through the portal' ((Get-Outcome $requested) -eq 'result=anchor_requested') (Get-Outcome $requested)
    }
    $anchored = $false
    for ($i = 0; $i -lt 30 -and -not $anchored; $i++) {
        $poll = Api $officerToken 'GET' "/api/v1/parcels/$parcelId/ledger"
        if ($poll.Status -eq 200 -and $poll.Data.ledgerStatus -eq 'ANCHORED') { $anchored = $true } else { Start-Sleep -Seconds 2 }
    }
    Assert-Condition 'the parcel is ANCHORED on the development ledger' $anchored
    $ledger = (Api $officerToken 'GET' "/api/v1/parcels/$parcelId/ledger").Data
    Assert-Condition 'the anchor carries a real 64-hex Fabric transaction ID and a block number' `
    ($ledger.anchor.fabricTxId -match '^[0-9a-f]{64}$' -and $null -ne $ledger.anchor.blockNumber) "tx=$($ledger.anchor.fabricTxId) block=$($ledger.anchor.blockNumber)"
    $ledgerPage = Send $officer 'GET' "$WebBaseUrl/officer/parcels/$parcelId"
    Assert-Condition 'parcel page shows the transaction ID and offers verification' `
    ($ledgerPage.Body -like "*$($ledger.anchor.fabricTxId)*" -and $ledgerPage.Body -like '*value="VERIFY"*')
    $crossVerify = Post-Form $officer "/officer/parcels/$parcelId/ledger" @{ action = 'VERIFY' } 'https://attacker.example'
    Assert-Condition 'cross-site ledger form POST is refused (CSRF)' ($crossVerify.Status -eq 403) "status=$($crossVerify.Status)"
    $verified = Post-Form $officer "/officer/parcels/$parcelId/ledger" @{ action = 'VERIFY' }
    Assert-Condition 'verification through the portal reports MATCH' ((Get-Outcome $verified) -eq 'result=verify_match') (Get-Outcome $verified)
    $replayAnchor = Api $officerToken 'POST' "/api/v1/parcels/$parcelId/ledger/anchor" @{}
    Assert-Condition 'requesting an anchored parcel again is an idempotent replay' `
    ($replayAnchor.Status -eq 200 -and $replayAnchor.Data.replayed -eq $true -and $replayAnchor.Data.ledger.anchor.fabricTxId -eq $ledger.anchor.fabricTxId) "status=$($replayAnchor.Status)"
    Assert-Condition 'ledger card HTML carries no JWT' (-not (Has-Jwt $ledgerPage.Body))
    $citizenView = Api $citizenToken 'GET' "/api/v1/applications/$($app.id)"
    Assert-Condition 'the citizen sees a plain integrity label and no transaction ID' `
    ($citizenView.Status -eq 200 -and $citizenView.Data.integrityRecordLabel -eq 'Integrity record created' -and $citizenView.Raw -notlike "*$($ledger.anchor.fabricTxId)*") "label=$($citizenView.Data.integrityRecordLabel)"
    $citizenLedger = Api $citizenToken 'GET' "/api/v1/parcels/$parcelId/ledger"
    Assert-Condition 'a citizen is refused the ledger status API (403)' ($citizenLedger.Status -eq 403) "status=$($citizenLedger.Status)"

    # -------------------------------------------------------------------------
    Write-Heading '2b. PR1-M8 prototype certificate, QR and public verification (real Fabric)'
    $certPage = Send $officer 'GET' "$WebBaseUrl/officer/parcels/$parcelId"
    Assert-Condition 'parcel page shows the prototype certificate card and the issue form' `
    ($certPage.Body -like '*Prototype certificate*' -and $certPage.Body -like '*value="ISSUE_CERTIFICATE"*')
    $issueFields = Get-FormFields $certPage.Body 'ISSUE_CERTIFICATE'
    $crossIssue = Post-Form $officer "/officer/parcels/$parcelId/certificate" $issueFields 'https://attacker.example'
    Assert-Condition 'cross-site certificate issue POST is refused (CSRF)' ($crossIssue.Status -eq 403) "status=$($crossIssue.Status)"
    $issued = Post-Form $officer "/officer/parcels/$parcelId/certificate" $issueFields
    $issueOutcome = Get-Outcome $issued
    Assert-Condition 'officer issues the certificate through the portal' ($issueOutcome -in @('result=certificate_issued', 'result=certificate_pending_anchor')) $issueOutcome
    $certId = $null
    if ($issued.Location -match '/officer/certificates/([0-9a-f-]{36})') { $certId = $matches[1] }
    Assert-Condition 'the portal redirects to the new certificate page' ($null -ne $certId) "location=$($issued.Location)"
    $replayIssue = Post-Form $officer "/officer/parcels/$parcelId/certificate" $issueFields
    Assert-Condition 'repeating the same issue form is an idempotent replay' (($replayIssue.Location -like "*$certId*") -and ((Get-Outcome $replayIssue) -eq 'result=certificate_replayed')) (Get-Outcome $replayIssue)
    $isIssued = $false
    for ($i = 0; $i -lt 30 -and -not $isIssued; $i++) {
        $certApi = Api $officerToken 'GET' "/api/v1/certificates/$certId"
        if ($certApi.Status -eq 200 -and $certApi.Data.status -eq 'ISSUED') { $isIssued = $true } else { Start-Sleep -Seconds 2 }
    }
    Assert-Condition 'the certificate becomes ISSUED only after its ledger commitment' $isIssued
    $cert = (Api $officerToken 'GET' "/api/v1/certificates/$certId").Data
    $issueCommit = @($cert.commitments) | Where-Object { $_.kind -eq 'ISSUE' } | Select-Object -First 1
    Assert-Condition 'the certificate commitment has a real 64-hex Fabric tx ID and a block' `
    ($issueCommit.status -eq 'ANCHORED' -and $issueCommit.fabricTxId -match '^[0-9a-f]{64}$' -and $null -ne $issueCommit.blockNumber) "tx=$($issueCommit.fabricTxId) block=$($issueCommit.blockNumber)"
    Assert-Condition 'the certificate number and PDF hash are well-formed' `
    ($cert.certificateNumber -match '^SLP-[0-9]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$' -and $cert.pdfSha256 -match '^[0-9a-f]{64}$')
    $certHtml = Send $officer 'GET' "$WebBaseUrl/officer/certificates/$certId"
    Assert-Condition 'certificate page shows the tx ID, the QR image with alt text and the prototype notice' `
    ($certHtml.Status -eq 200 -and $certHtml.Body -like "*$($issueCommit.fabricTxId)*" -and $certHtml.Body -like '*alt="QR code linking to the public verification page*' -and $certHtml.Body -like '*NOT A LEGALLY BINDING LAND TITLE*')
    Assert-Condition 'the land officer is not offered revocation' ($certHtml.Body -notlike '*name="action" value="REVOKE"*')
    Assert-Condition 'certificate page HTML carries no JWT' (-not (Has-Jwt $certHtml.Body))
    $pdfReq = New-Object System.Net.Http.HttpRequestMessage('GET', "$WebBaseUrl/officer/certificates/$certId/pdf")
    $null = $pdfReq.Headers.TryAddWithoutValidation('Cookie', (Get-CookieHeader $officer "$WebBaseUrl/"))
    $pdfResp = $officer.Client.SendAsync($pdfReq).GetAwaiter().GetResult()
    $pdfBytes = $pdfResp.Content.ReadAsByteArrayAsync().GetAwaiter().GetResult()
    $pdfHash = ([System.BitConverter]::ToString([System.Security.Cryptography.SHA256]::Create().ComputeHash($pdfBytes))).Replace('-', '').ToLowerInvariant()
    Assert-Condition 'officer downloads the exact PDF: application/pdf, %PDF-, SHA-256 equals the recorded hash' `
    ([int]$pdfResp.StatusCode -eq 200 -and "$($pdfResp.Content.Headers.ContentType)" -like 'application/pdf*' -and [System.Text.Encoding]::ASCII.GetString($pdfBytes, 0, 5) -eq '%PDF-' -and $pdfHash -eq $cert.pdfSha256) "status=$([int]$pdfResp.StatusCode) hash=$pdfHash"
    $publicId = $cert.publicVerificationId
    $anon = New-Session
    $publicPage = Send $anon 'GET' "$WebBaseUrl/verify/$publicId"
    $ownerName = @($cert.snapshot.owners)[0].displayName
    Assert-Condition 'the public page (no login) reports VALID with the prototype disclaimer' `
    ($publicPage.Status -eq 200 -and $publicPage.Body -like '*VALID prototype certificate*' -and $publicPage.Body -like '*NOT A LEGALLY BINDING LAND TITLE*') "status=$($publicPage.Status)"
    Assert-Condition 'the public page masks the owner and shows no tx ID, object key or internal id' `
    ($publicPage.Body -notlike "*$ownerName*" -and $publicPage.Body -notlike "*$($issueCommit.fabricTxId)*" -and $publicPage.Body -notlike '*certificates/20*' -and $publicPage.Body -notlike "*$certId*")
    $publicApi = $api.GetAsync("$ApiBaseUrl/api/v1/public/certificates/$publicId").GetAwaiter().GetResult().Content.ReadAsStringAsync().GetAwaiter().GetResult() | ConvertFrom-Json
    Assert-Condition 'the public API returns VALID with a masked owner name' ($publicApi.result -eq 'VALID' -and $publicApi.ownerName -like '*`**' -and $publicApi.ownerName -ne $ownerName) "owner=$($publicApi.ownerName)"
    $unknown = $api.GetAsync("$ApiBaseUrl/api/v1/public/certificates/$('A' * 32)").GetAwaiter().GetResult().Content.ReadAsStringAsync().GetAwaiter().GetResult() | ConvertFrom-Json
    Assert-Condition 'an unknown public reference gets the generic INVALID answer' ($unknown.result -eq 'INVALID' -and $null -eq $unknown.certificateNumber)

    function Post-Pdf($Session, [string] $PublicId, [byte[]] $Bytes, [string] $Origin = $WebBaseUrl) {
        $multipart = New-Object System.Net.Http.MultipartFormDataContent
        $part = New-Object System.Net.Http.ByteArrayContent(, $Bytes)
        $part.Headers.ContentType = New-Object System.Net.Http.Headers.MediaTypeHeaderValue('application/pdf')
        $multipart.Add($part, 'file', 'certificate.pdf')
        return Send $Session 'POST' "$WebBaseUrl/verify/$PublicId/check" $multipart @{ Origin = $Origin }
    }
    $genuine = Post-Pdf $anon $publicId $pdfBytes
    Assert-Condition 'public PDF check of the genuine file reports MATCH' ($genuine.Location -like '*pdf=match*') "location=$($genuine.Location)"
    $tampered = [byte[]]$pdfBytes.Clone()
    $tampered[[int]($tampered.Length / 2)] = $tampered[[int]($tampered.Length / 2)] -bxor 1
    $mismatch = Post-Pdf $anon $publicId $tampered
    Assert-Condition 'public PDF check of a one-byte-modified copy reports MISMATCH' ($mismatch.Location -like '*pdf=mismatch*') "location=$($mismatch.Location)"
    $crossPdf = Post-Pdf $anon $publicId $pdfBytes 'https://attacker.example'
    Assert-Condition 'cross-site public PDF check POST is refused (CSRF)' ($crossPdf.Status -eq 403) "status=$($crossPdf.Status)"
    $mine = Api $citizenToken 'GET' '/api/v1/me/certificates'
    $mineItem = @($mine.Data.items) | Where-Object { $_.id -eq $certId } | Select-Object -First 1
    Assert-Condition 'the citizen owner sees the certificate without ledger diagnostics' `
    ($null -ne $mineItem -and $mineItem.status -eq 'ISSUED' -and $mine.Raw -notlike "*$($issueCommit.fabricTxId)*") "status=$($mine.Status)"
    $citizenPdf = Api $citizenToken 'GET' "/api/v1/me/certificates/$certId/pdf"
    Assert-Condition 'the citizen owner can download the certificate PDF' ($citizenPdf.Status -eq 200)
    $link = Api $citizenToken 'POST' "/api/v1/me/certificates/$certId/download-link" @{}
    Assert-Condition 'the citizen gets a short-lived signed download path (no S3 URL)' `
    ($link.Status -eq 200 -and $link.Data.path -like '/api/v1/certificate-downloads/*' -and $link.Raw -notlike '*8333*' -and $link.Raw -notlike '*X-Amz*')
    $otherToken = Get-Token 'ibrahim.citizen'
    $otherPdf = Api $otherToken 'GET' "/api/v1/me/certificates/$certId/pdf"
    Assert-Condition 'another citizen cannot download this certificate (404)' ($otherPdf.Status -eq 404) "status=$($otherPdf.Status)"
    $forgedRevoke = Post-Form $officer "/officer/certificates/$certId/actions" @{ action = 'REVOKE'; reasonCode = 'SYNTHETIC_TEST'; reason = 'forged'; idempotencyKey = "web-$([guid]::NewGuid())" }
    Assert-Condition 'the API refuses a forged land-officer revocation' ((Get-Outcome $forgedRevoke) -eq 'error=forbidden') (Get-Outcome $forgedRevoke)
    $admin = Login-Portal $AdminUser "/officer/certificates/$certId"
    Assert-Condition 'national_admin portal login completes' ($null -ne $admin)
    if ($null -ne $admin) {
        $adminPage = Send $admin 'GET' "$WebBaseUrl/officer/certificates/$certId"
        $revokeFields = Get-FormFields $adminPage.Body 'REVOKE'
        Assert-Condition 'the national administrator is offered revocation' ($null -ne $revokeFields)
        $noReason = $revokeFields.Clone(); $noReason['reasonCode'] = 'SYNTHETIC_TEST'
        $refused = Post-Form $admin "/officer/certificates/$certId/actions" $noReason
        Assert-Condition 'revocation without a reason is refused' ((Get-Outcome $refused) -eq 'error=reason_required') (Get-Outcome $refused)
        $withReason = $revokeFields.Clone(); $withReason['reasonCode'] = 'SYNTHETIC_TEST'; $withReason['reason'] = 'Synthetic e2e revocation.'
        $revoked = Post-Form $admin "/officer/certificates/$certId/actions" $withReason
        Assert-Condition 'the national administrator revokes with a reason' ((Get-Outcome $revoked) -eq 'result=certificate_revoked') (Get-Outcome $revoked)
        $revokedPublic = Send (New-Session) 'GET' "$WebBaseUrl/verify/$publicId"
        Assert-Condition 'public verification now reports REVOKED' ($revokedPublic.Body -like '*REVOKED*' -and $revokedPublic.Body -notlike '*VALID prototype certificate*')
        $revokeAnchored = $false
        for ($i = 0; $i -lt 30 -and -not $revokeAnchored; $i++) {
            $after = (Api $officerToken 'GET' "/api/v1/certificates/$certId").Data
            $rc = @($after.commitments) | Where-Object { $_.kind -eq 'REVOKE' } | Select-Object -First 1
            if ($rc.status -eq 'ANCHORED') { $revokeAnchored = $true } else { Start-Sleep -Seconds 2 }
        }
        Assert-Condition 'the revocation is appended to the ledger (REVOKE commitment ANCHORED)' $revokeAnchored
        $after = (Api $officerToken 'GET' "/api/v1/certificates/$certId").Data
        Assert-Condition 'the original PDF hash and history are retained after revocation' `
        ($after.pdfSha256 -eq $cert.pdfSha256 -and (@($after.history).eventType -contains 'ISSUED') -and (@($after.history).eventType -contains 'REVOKED'))
        try { $null = Send $admin 'GET' "$WebBaseUrl/api/auth/logout" } catch { }
    }

    # -------------------------------------------------------------------------
    Write-Heading '2c. PR1-M9 ownership transfer, supersession and replacement (real Fabric)'
    # A fresh ISSUED certificate for the same parcel (the 2b one is revoked).
    $reissue = Api $officerToken 'POST' "/api/v1/parcels/$parcelId/certificates" @{ processNow = $true } @{ 'Idempotency-Key' = "web-e2e-m9-cert-$([guid]::NewGuid())" }
    Assert-Condition 'a current certificate is issued for the parcel before the transfer' ($reissue.Status -in 200, 201) "status=$($reissue.Status)"
    $oldCertId = $reissue.Data.certificate.id
    $oldIssued = $false
    for ($i = 0; $i -lt 30 -and -not $oldIssued; $i++) {
        $c = Api $officerToken 'GET' "/api/v1/certificates/$oldCertId"
        if ($c.Status -eq 200 -and $c.Data.status -eq 'ISSUED') { $oldIssued = $true } else { Start-Sleep -Seconds 2 }
    }
    Assert-Condition 'that certificate is ISSUED' $oldIssued
    $oldCert = (Api $officerToken 'GET' "/api/v1/certificates/$oldCertId").Data
    $recipientCode = (Api $otherToken 'GET' '/api/v1/me/transfer-recipient-code').Data.recipientCode
    Assert-Condition 'the recipient has an opaque recipient code' ($recipientCode -match '^RCP-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$') "code=$recipientCode"
    $holdings = Api $citizenToken 'GET' '/api/v1/me/parcels'
    $held = @($holdings.Data.items) | Where-Object { $_.parcelId -eq $parcelId } | Select-Object -First 1
    Assert-Condition 'the owner holds the parcel and may request a transfer' ($null -ne $held -and $held.canRequestTransfer -eq $true)
    $requested = Api $citizenToken 'POST' '/api/v1/me/transfers' @{ parcelId = $parcelId; recipientCode = $recipientCode; expectedOwnershipStateRef = $held.ownershipStateRef; notes = 'Synthetic e2e transfer.' } @{ 'Idempotency-Key' = "web-e2e-m9-req-$([guid]::NewGuid())" }
    Assert-Condition 'the owner submits a transfer request (201)' ($requested.Status -eq 201) "status=$($requested.Status)"
    $transferId = $requested.Data.id
    $transferRef = $requested.Data.transferRef
    $stolen = Api $otherToken 'POST' '/api/v1/me/transfers' @{ parcelId = $parcelId; recipientCode = $recipientCode; expectedOwnershipStateRef = $held.ownershipStateRef } @{ 'Idempotency-Key' = "web-e2e-m9-bola-$([guid]::NewGuid())" }
    Assert-Condition 'another citizen cannot transfer this parcel (403)' ($stolen.Status -eq 403) "status=$($stolen.Status)"
    $tQueue = Send $officer 'GET' "$WebBaseUrl/officer/transfers"
    Assert-Condition 'the officer transfer queue lists the request' ($tQueue.Status -eq 200 -and $tQueue.Body -like "*$transferRef*") "status=$($tQueue.Status)"
    $tPath = "/officer/transfers/$transferId"
    $tPage = Send $officer 'GET' "$WebBaseUrl$tPath"
    $startT = Get-FormFields $tPage.Body 'START_REVIEW'
    Assert-Condition 'the transfer workspace offers start-review' ($null -ne $startT)
    $crossT = Post-Form $officer "$tPath/actions" $startT 'https://attacker.example'
    Assert-Condition 'cross-site transfer form POST is refused (CSRF)' ($crossT.Status -eq 403) "status=$($crossT.Status)"
    $startedT = Post-Form $officer "$tPath/actions" $startT
    Assert-Condition 'start review through the portal' ((Get-Outcome $startedT) -eq 'result=transfer_review_started') (Get-Outcome $startedT)
    $approveT = Get-FormFields (Send $officer 'GET' "$WebBaseUrl$tPath").Body 'APPROVE_TRANSFER'
    Assert-Condition 'the approve form is offered under review' ($null -ne $approveT)
    $approvedT = Post-Form $officer "$tPath/actions" $approveT
    Assert-Condition 'approve the transfer through the portal' ((Get-Outcome $approvedT) -eq 'result=transfer_approved') (Get-Outcome $approvedT)
    $done = $false
    for ($i = 0; $i -lt 45 -and -not $done; $i++) {
        $td = Api $officerToken 'GET' "/api/v1/officer/transfers/$transferId"
        $live = @($td.Data.replacementCertificates) | Where-Object { $_.status -eq 'ISSUED' }
        if ($td.Data.ledgerStatus -eq 'ANCHORED' -and $null -ne $live) { $done = $true }
        elseif ($td.Data.allowedActions -contains 'ISSUE_REPLACEMENT') { $null = Post-Form $officer "$tPath/actions" @{ action = 'ISSUE_REPLACEMENT' }; Start-Sleep -Seconds 2 }
        else { Start-Sleep -Seconds 2 }
    }
    Assert-Condition 'the transfer is ANCHORED and the replacement certificate ISSUED' $done
    $td = (Api $officerToken 'GET' "/api/v1/officer/transfers/$transferId").Data
    $newCert = @($td.replacementCertificates) | Where-Object { $_.status -eq 'ISSUED' } | Select-Object -First 1
    Assert-Condition 'the transfer anchor has a real 64-hex Fabric tx ID and a block' `
    ($td.anchor.fabricTxId -match '^[0-9a-f]{64}$' -and $null -ne $td.anchor.blockNumber) "tx=$($td.anchor.fabricTxId) block=$($td.anchor.blockNumber)"
    Assert-Condition 'history kept: previous interest closed, new one current' `
    (@(@($td.ownershipHistory) | Where-Object { -not $_.isCurrent }).Count -ge 1 -and @($td.currentOwnership).Count -eq 1 -and @($td.currentOwnership)[0].sourceEvent -eq 'TRANSFER') "closed=$(@(@($td.ownershipHistory) | Where-Object { -not $_.isCurrent }).Count) current=$(@($td.currentOwnership).Count) source=$(@($td.currentOwnership)[0].sourceEvent)"
    $tHtml = Send $officer 'GET' "$WebBaseUrl$tPath"
    Assert-Condition 'the workspace shows the tx ID, the history and the prototype notice, no JWT' `
    ($tHtml.Body -like "*$($td.anchor.fabricTxId)*" -and $tHtml.Body -like '*Full ownership history*' -and $tHtml.Body -like '*NOT a legally binding*' -and -not (Has-Jwt $tHtml.Body))
    $oldAfter = (Api $officerToken 'GET' "/api/v1/certificates/$oldCertId").Data
    Assert-Condition 'the previous certificate is SUPERSEDED, linked, its PDF hash unchanged' `
    ($oldAfter.status -eq 'SUPERSEDED' -and $oldAfter.supersededByCertificateId -eq $newCert.id -and $oldAfter.pdfSha256 -eq $oldCert.pdfSha256)
    $oldPublic = Send (New-Session) 'GET' "$WebBaseUrl/verify/$($oldCert.publicVerificationId)"
    Assert-Condition 'public page: old certificate SUPERSEDED, names the replacement number' `
    ($oldPublic.Body -like '*SUPERSEDED*' -and $oldPublic.Body -like "*$($newCert.certificateNumber)*" -and $oldPublic.Body -notlike '*VALID prototype certificate*')
    $newFull = (Api $officerToken 'GET' "/api/v1/certificates/$($newCert.id)").Data
    $newPublic = Send (New-Session) 'GET' "$WebBaseUrl/verify/$($newFull.publicVerificationId)"
    $newOwner = @($newFull.snapshot.owners)[0].displayName
    Assert-Condition 'public page: replacement VALID with the new owner masked' `
    ($newPublic.Body -like '*VALID prototype certificate*' -and $newPublic.Body -notlike "*$newOwner*")
    $ownerAfter = @((Api $citizenToken 'GET' '/api/v1/me/parcels').Data.items) | Where-Object { $_.parcelId -eq $parcelId }
    $recipientAfter = @((Api $otherToken 'GET' '/api/v1/me/parcels').Data.items) | Where-Object { $_.parcelId -eq $parcelId }
    Assert-Condition 'the previous owner no longer holds the parcel; the new owner does' ($null -eq $ownerAfter -and $null -ne $recipientAfter)
    $citizenTransfer = Api $otherToken 'GET' "/api/v1/me/transfers/$transferId"
    Assert-Condition 'the new owner sees the approved transfer without ledger diagnostics' `
    ($citizenTransfer.Status -eq 200 -and $citizenTransfer.Data.direction -eq 'INCOMING' -and $citizenTransfer.Raw -notlike "*$($td.anchor.fabricTxId)*")
    Write-Host "        M9 evidence: transfer=$transferRef tx=$($td.anchor.fabricTxId) block=$($td.anchor.blockNumber) superseded=$($oldCert.certificateNumber) replacement=$($newCert.certificateNumber)" -ForegroundColor DarkGray
}

# -----------------------------------------------------------------------------
Write-Heading '3. Registration rejection'
$app2 = New-SubmittedApplication $citizenToken
$app2Path = "/officer/applications/$($app2.id)"
$reject = Get-FormFields (Send $officer 'GET' "$WebBaseUrl$app2Path").Body 'REJECT_REGISTRATION'
Assert-Condition 'reject form is offered for a SUBMITTED case' ($null -ne $reject)
$noReason = Post-Form $officer "$app2Path/actions" $reject
Assert-Condition 'rejection without a reason is refused' ((Get-Outcome $noReason) -eq 'error=reason_required') (Get-Outcome $noReason)
$withReason = $reject.Clone(); $withReason['reason'] = 'Synthetic e2e: the claim evidence is insufficient.'; $withReason['idempotencyKey'] = "web-$([guid]::NewGuid())"
$rejected = Post-Form $officer "$app2Path/actions" $withReason
Assert-Condition 'rejection with a reason succeeds' ((Get-Outcome $rejected) -eq 'result=registration_rejected') (Get-Outcome $rejected)
$after = Api $officerToken 'GET' "/api/v1/officer/applications/$($app2.id)"
Assert-Condition 'rejected case is REJECTED with no parcel' ($after.Data.status -eq 'REJECTED' -and -not $after.Data.registeredParcelId)

# -----------------------------------------------------------------------------
Write-Heading '4. Registration-time PostGIS conflict (seeded case F)'
$fQueue = Api $officerToken 'GET' '/api/v1/officer/review-queue?reference=APP-2026-996006'
$caseF = @($fQueue.Data.items) | Where-Object { $_.referenceNo -eq 'APP-2026-996006' } | Select-Object -First 1
if ($null -eq $caseF -or $caseF.status -ne 'SURVEY_ACCEPTED') {
    Assert-Condition 'seeded case F is available (SURVEY_ACCEPTED)' $false 'Run db-seed on a migrated database first.'
}
else {
    $fPath = "/officer/applications/$($caseF.id)"
    $fApprove = Get-FormFields (Send $officer 'GET' "$WebBaseUrl$fPath").Body 'APPROVE_REGISTRATION'
    $fApprove['interestType'] = 'FREEHOLD_SOLE'
    $conflict = Post-Form $officer "$fPath/actions" $fApprove
    Assert-Condition 'approval of an overlapping boundary is refused (parcel_conflict)' ((Get-Outcome $conflict) -eq 'error=parcel_conflict') (Get-Outcome $conflict)
    $fAfter = Api $officerToken 'GET' "/api/v1/officer/applications/$($caseF.id)"
    Assert-Condition 'case F is unchanged and unregistered' ($fAfter.Data.status -eq 'SURVEY_ACCEPTED' -and -not $fAfter.Data.registeredParcelId)
}

# -----------------------------------------------------------------------------
Write-Heading '5. Role boundaries'
$district = Login-Portal $DistrictUser '/officer/queue'
Assert-Condition 'district_admin portal login completes' ($null -ne $district)
if ($null -ne $district) {
    $bQueue = Api $officerToken 'GET' '/api/v1/officer/review-queue?reference=APP-2026-996002'
    $caseB = @($bQueue.Data.items) | Where-Object { $_.referenceNo -eq 'APP-2026-996002' } | Select-Object -First 1
    if ($null -ne $caseB) {
        $bPage = Send $district 'GET' "$WebBaseUrl/officer/applications/$($caseB.id)"
        Assert-Condition 'district_admin can view a case' ($bPage.Status -eq 200)
        Assert-Condition 'district_admin is not offered the approval form' ($bPage.Body -notlike '*name="action" value="APPROVE_REGISTRATION"*')
        $forged = Post-Form $district "/officer/applications/$($caseB.id)/actions" @{
            action = 'APPROVE_REGISTRATION'; expectedVersion = [string]$caseB.version
            interestType = 'FREEHOLD_SOLE'; idempotencyKey = "web-$([guid]::NewGuid())"
        }
        Assert-Condition 'the API refuses a forged district_admin approval' ((Get-Outcome $forged) -eq 'error=forbidden') (Get-Outcome $forged)
    }
}
$citizen = Login-Portal $CitizenUser '/officer/queue'
if ($null -ne $citizen) {
    $citizenQueue = Send $citizen 'GET' "$WebBaseUrl/officer/queue"
    Assert-Condition 'a citizen is refused the review queue' `
    ($citizenQueue.Status -in 302, 303, 307 -and $citizenQueue.Location -like '*not-authorised*') "status=$($citizenQueue.Status)"
}
else { Assert-Condition 'citizen portal login completes' $false }

}
catch {
    # A missing form or failed setup step is a failure, never a silent skip.
    Assert-Condition 'the scenario ran to completion' $false ("stopped: " + $_.Exception.Message)
}
finally {
    foreach ($s in @($officer, $district, $citizen, $qaPortal, $capturer)) {
        if ($null -ne $s) { try { $null = Send $s 'GET' "$WebBaseUrl/api/auth/logout" } catch { } }
    }
}

Write-Host ''
Write-Host ('=' * 62) -ForegroundColor DarkGray
if ($script:Failures.Count -eq 0) {
    Write-Host "WEB OFFICER E2E PASSED - all $script:Checks checks." -ForegroundColor Green
    exit 0
}
Write-Host "WEB OFFICER E2E FAILED - $($script:Failures.Count) of $script:Checks checks:" -ForegroundColor Red
foreach ($failure in $script:Failures) { Write-Host "  - $failure" -ForegroundColor Red }
exit 1
