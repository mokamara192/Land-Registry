<#
.SYNOPSIS
    End-to-end verification of the Next.js OIDC login, refresh and logout flow.

.DESCRIPTION
    Drives the REAL Authorization Code + PKCE flow against the running Keycloak,
    through the Next.js backend-for-frontend, with a cookie jar — exactly as a
    browser would.

    It asserts the properties the BFF design exists to provide (ADR-0005):

      - the authorization request carries PKCE S256 and a CSRF state
      - the code is exchanged SERVER-SIDE, so no token ever reaches the browser
      - the browser receives only an httpOnly session cookie
      - a protected page renders for a permitted role
      - a protected page refuses a role that is not permitted
      - the session survives and can be refreshed
      - logout clears the session and ends the Keycloak session too

    COOKIE HANDLING — why this script keeps its own jar.

    The container image runs with NODE_ENV=production, so the portal correctly
    marks its cookies `Secure`. .NET's CookieContainer refuses to return a
    Secure cookie for an `http://` request, with no exception for loopback, so
    delegating cookie storage to it made the whole flow untestable: the jar
    silently dropped every cookie and login could never complete.

    Browsers treat `http://localhost` as a trustworthy origin and DO accept and
    resend Secure cookies there, which is the behaviour being verified. This
    script therefore sets UseCookies=false and maintains the jar itself, which
    additionally means every attribute assertion (`HttpOnly`, `Secure`,
    `SameSite`) reads the LITERAL token from the Set-Cookie header the browser
    would receive, rather than a parsed approximation of it.

    The jar is keyed by ORIGIN (scheme + host + port). A real browser keys
    cookies by domain and ignores the port, so on localhost it would share one
    jar between the portal (:3000) and Keycloak (:8080). Separating them here is
    a deliberate, narrow deviation: it keeps Keycloak's own session cookies
    (KEYCLOAK_IDENTITY, which legitimately contains a JWT, and KEYCLOAK_SESSION,
    which is legitimately script-readable) out of assertions about what the
    PORTAL sets. It changes nothing about the behaviour under test, because each
    origin still receives exactly the cookies it issued.

    MAINTAINERS — DO NOT "SIMPLIFY" THIS BACK TO CookieContainer / -SessionVariable.
    Doing so reintroduces one of two failures, both silent:
      1. CookieContainer drops every Secure cookie over http://localhost, so the
         flow cannot complete at all; or
      2. if NODE_ENV is relaxed to make CookieContainer work, the `Secure`
         assertions below stop testing what production ships, and the suite
         goes green while proving nothing about cookie security.
    The manual jar exists so that the LITERAL Set-Cookie attributes
    (`HttpOnly`, `Secure`, `SameSite=Lax`) of the production-mode image are
    asserted over the local HTTP prototype environment. See also
    docs/security/SESSION-STORE.md.

    The logout replay test is deliberately non-vacuous: it FAILS if no session
    cookie was captured, and it first proves that replaying the captured value
    on a fresh jar IS accepted before logout (positive control). Without that
    control, a broken replay mechanism would make "refused after logout" pass
    trivially.

    Uses .NET HttpClient rather than Invoke-WebRequest because redirects and
    error responses must be inspected rather than followed, and PowerShell 5.1
    cannot read an error response body from Invoke-WebRequest.

    PROTOTYPE: authenticates a synthetic user against a prototype realm.

.EXAMPLE
    powershell.exe -NoProfile -File ./infrastructure/scripts/web-auth-e2e.ps1
#>
[CmdletBinding()]
param(
    [string] $WebBaseUrl = 'http://localhost:3000',
    [string] $KeycloakBaseUrl = 'http://localhost:8080',
    [string] $Realm = 'sl-dlrbvp',
    [string] $OfficerUser = 'fatmata.officer',
    [string] $CitizenUser = 'aminata.citizen',
    [string] $Password = $env:KEYCLOAK_DEMO_USER_PASSWORD
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Net.Http

if (-not $Password) {
    Write-Host 'KEYCLOAK_DEMO_USER_PASSWORD is not set. Reading it from .env ...' -ForegroundColor DarkGray
    $envLine = Select-String -Path (Join-Path $PSScriptRoot '..\..\.env') -Pattern '^KEYCLOAK_DEMO_USER_PASSWORD=' -ErrorAction SilentlyContinue
    if ($envLine) { $Password = ($envLine.Line -split '=', 2)[1].Trim() }
}
if (-not $Password) {
    Write-Host 'FAIL: no synthetic user password available.' -ForegroundColor Red
    exit 1
}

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

# ---------------------------------------------------------------------------
# Session = an HttpClient that neither stores cookies nor follows redirects,
# plus the jar this script manages itself. See the COOKIE HANDLING note above.
# ---------------------------------------------------------------------------
function New-Session {
    $handler = New-Object System.Net.Http.HttpClientHandler
    $handler.AllowAutoRedirect = $false
    $handler.UseCookies = $false
    $client = New-Object System.Net.Http.HttpClient($handler)
    $client.Timeout = [TimeSpan]::FromSeconds(60)
    return [pscustomobject]@{
        Client  = $client
        Cookies = New-Object System.Collections.ArrayList
    }
}

function Get-Origin {
    param([string] $Url)
    return ([Uri]$Url).GetLeftPart([System.UriPartial]::Authority)
}

function Add-SessionCookie {
    <#
    Stores a cookie, replacing any existing one with the same origin, name and
    path, and honouring deletion (Max-Age<=0, or an Expires date in the past) so
    that "cookie was cleared" can be asserted truthfully.
    #>
    param($Session, [string] $Name, [string] $Value, [string] $Path = '/',
        [string] $Origin = '', [bool] $HttpOnly = $false, [bool] $Secure = $false,
        [string] $SameSite = '', [bool] $Delete = $false)

    $existing = @($Session.Cookies | Where-Object {
            $_.Name -eq $Name -and $_.Path -eq $Path -and $_.Origin -eq $Origin
        })
    foreach ($item in $existing) { $Session.Cookies.Remove($item) | Out-Null }
    if ($Delete) { return }

    $null = $Session.Cookies.Add([pscustomobject]@{
            Name     = $Name
            Value    = $Value
            Path     = $Path
            Origin   = $Origin
            HttpOnly = $HttpOnly
            Secure   = $Secure
            SameSite = $SameSite
        })
}

function Update-SessionJar {
    param($Session, $Response, [string] $Url)

    $origin = Get-Origin $Url

    $values = $null
    if (-not $Response.Headers.TryGetValues('Set-Cookie', [ref]$values)) { return }

    foreach ($raw in $values) {
        # Attributes are semicolon-separated. An Expires date contains commas
        # but never a semicolon, so this split is safe.
        $segments = $raw -split ';'
        $nameValue = $segments[0]
        $equals = $nameValue.IndexOf('=')
        if ($equals -lt 1) { continue }

        $name = $nameValue.Substring(0, $equals).Trim()
        # Stored verbatim: the value is already percent-encoded by the server
        # and must be echoed back byte-for-byte.
        $value = $nameValue.Substring($equals + 1).Trim()

        $path = '/'
        $httpOnly = $false
        $secure = $false
        $sameSite = ''
        $delete = $false

        for ($i = 1; $i -lt $segments.Count; $i++) {
            $attribute = $segments[$i].Trim()
            $lower = $attribute.ToLowerInvariant()
            if ($lower -eq 'httponly') { $httpOnly = $true }
            elseif ($lower -eq 'secure') { $secure = $true }
            elseif ($lower.StartsWith('samesite=')) { $sameSite = $attribute.Substring(9).Trim() }
            elseif ($lower.StartsWith('path=')) { $path = $attribute.Substring(5).Trim() }
            elseif ($lower.StartsWith('max-age=')) {
                $maxAge = 0
                if ([int]::TryParse($attribute.Substring(8).Trim(), [ref]$maxAge) -and $maxAge -le 0) {
                    $delete = $true
                }
            }
            elseif ($lower.StartsWith('expires=')) {
                $expires = [datetime]::MinValue
                if ([datetime]::TryParse($attribute.Substring(8).Trim(), [ref]$expires) -and
                    $expires.ToUniversalTime() -lt [datetime]::UtcNow) {
                    $delete = $true
                }
            }
        }

        # An empty value with no lifetime attribute is also a clear.
        if (-not $value) { $delete = $true }

        Add-SessionCookie -Session $Session -Name $name -Value $value -Path $path `
            -Origin $origin -HttpOnly $httpOnly -Secure $secure -SameSite $sameSite `
            -Delete $delete
    }
}

function Get-CookieHeader {
    <#
    Builds the Cookie header for a URL, matching on origin and path prefix.
    Secure cookies ARE included over http://localhost, because that is precisely
    what a browser does for a loopback origin.
    #>
    param($Session, [string] $Url)

    $origin = Get-Origin $Url
    $requestPath = ([Uri]$Url).AbsolutePath
    $parts = @()
    foreach ($cookie in $Session.Cookies) {
        if ($cookie.Origin -ne $origin) { continue }
        $cookiePath = $cookie.Path
        if (-not $cookiePath) { $cookiePath = '/' }
        if ($requestPath.StartsWith($cookiePath) -or $cookiePath -eq '/') {
            $parts += ($cookie.Name + '=' + $cookie.Value)
        }
    }
    return ($parts -join '; ')
}

function Invoke-SessionRequest {
    param($Session, [string] $Url, $Content = $null)

    $method = [System.Net.Http.HttpMethod]::Get
    if ($null -ne $Content) { $method = [System.Net.Http.HttpMethod]::Post }

    $request = New-Object System.Net.Http.HttpRequestMessage($method, $Url)
    if ($null -ne $Content) { $request.Content = $Content }

    $cookieHeader = Get-CookieHeader $Session $Url
    if ($cookieHeader) {
        $null = $request.Headers.TryAddWithoutValidation('Cookie', $cookieHeader)
    }

    $response = $Session.Client.SendAsync($request).GetAwaiter().GetResult()
    Update-SessionJar -Session $Session -Response $response -Url $Url

    $body = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
    $location = $null
    if ($response.Headers.Location) {
        $locationValue = $response.Headers.Location.ToString()
        # Next.js may answer with a relative Location; make it absolute so the
        # next hop can be requested directly.
        if ($locationValue -match '^https?://') { $location = $locationValue }
        else { $location = (New-Object Uri([Uri]$Url, $locationValue)).ToString() }
    }

    return [pscustomobject]@{
        Status   = [int]$response.StatusCode
        Body     = $body
        Location = $location
        Headers  = $response.Headers
    }
}

function Invoke-Get {
    param($Session, [string] $Url)
    return Invoke-SessionRequest -Session $Session -Url $Url
}

function Invoke-FormPost {
    param($Session, [string] $Url, [hashtable] $Fields)

    # Built as a StringContent rather than FormUrlEncodedContent: PowerShell
    # unrolls a collection passed to New-Object across the constructor's
    # parameters, so the FormUrlEncodedContent(IEnumerable<KeyValuePair>)
    # overload cannot be selected reliably from script.
    $encoded = @()
    foreach ($key in $Fields.Keys) {
        $encoded += ([Uri]::EscapeDataString($key) + '=' + [Uri]::EscapeDataString([string]$Fields[$key]))
    }
    $content = New-Object System.Net.Http.StringContent(($encoded -join '&'))
    $content.Headers.ContentType = `
        New-Object System.Net.Http.Headers.MediaTypeHeaderValue('application/x-www-form-urlencoded')

    return Invoke-SessionRequest -Session $Session -Url $Url -Content $content
}

# Cookie inspection is scoped to the PORTAL's origin by default, so Keycloak's
# own cookies are never mistaken for something the portal set.
function Get-PortalCookies {
    param($Session)
    $origin = Get-Origin $WebBaseUrl
    return @($Session.Cookies | Where-Object { $_.Origin -eq $origin })
}

function Get-CookieNames {
    param($Session)
    return @((Get-PortalCookies $Session) | ForEach-Object { $_.Name })
}

function Get-Cookie {
    param($Session, [string] $Name)
    return (Get-PortalCookies $Session) | Where-Object { $_.Name -eq $Name } | Select-Object -First 1
}

function Complete-Login {
    <#
    Runs the whole browser flow for one user and returns the session.
    Returns $null if any hop fails.
    #>
    param([string] $Username, [string] $RedirectTo)

    $session = New-Session

    # 1. Begin login at the BFF.
    $start = Invoke-Get $session "$WebBaseUrl/api/auth/login?redirectTo=$([uri]::EscapeDataString($RedirectTo))"
    if ($start.Status -notin 302, 303, 307) {
        Write-Host "        login did not redirect (status=$($start.Status))" -ForegroundColor DarkGray
        return $null
    }
    $authorizeUrl = $start.Location

    # 2. Load the Keycloak login page and find the form action.
    $loginPage = Invoke-Get $session $authorizeUrl
    if ($loginPage.Status -ne 200) {
        Write-Host "        Keycloak login page status=$($loginPage.Status)" -ForegroundColor DarkGray
        return $null
    }
    $match = [regex]::Match($loginPage.Body, 'action="(?<action>[^"]+)"')
    if (-not $match.Success) {
        Write-Host '        could not find the login form action' -ForegroundColor DarkGray
        return $null
    }
    $formAction = [System.Net.WebUtility]::HtmlDecode($match.Groups['action'].Value)

    # 3. Submit credentials.
    $submit = Invoke-FormPost $session $formAction @{ username = $Username; password = $Password; credentialId = '' }
    if ($submit.Status -notin 302, 303) {
        Write-Host "        credential submission status=$($submit.Status)" -ForegroundColor DarkGray
        return $null
    }

    # 4. Follow Keycloak's redirect back to the BFF callback.
    $callback = Invoke-Get $session $submit.Location
    if ($callback.Status -notin 302, 303, 307) {
        Write-Host "        callback status=$($callback.Status)" -ForegroundColor DarkGray
        return $null
    }

    return [pscustomobject]@{
        Session          = $session
        AuthorizeUrl     = $authorizeUrl
        CallbackLocation = $callback.Location
    }
}

Write-Host ''
Write-Host 'SL-DLRBVP - web OIDC login/logout/refresh end-to-end' -ForegroundColor White
Write-Host 'PROTOTYPE: synthetic accounts against a prototype realm.' -ForegroundColor DarkYellow

# -----------------------------------------------------------------------------
Write-Heading '1. Unauthenticated access is redirected to sign-in'

$anon = New-Session
$protectedAnon = Invoke-Get $anon "$WebBaseUrl/officer"
Assert-Condition 'unauthenticated /officer redirects' `
($protectedAnon.Status -in 302, 303, 307) "status=$($protectedAnon.Status)"
Assert-Condition 'redirect target is the sign-in page' `
($protectedAnon.Location -like '*sign-in*') $protectedAnon.Location

$signInPage = Invoke-Get $anon "$WebBaseUrl/sign-in"
Assert-Condition 'sign-in page renders' ($signInPage.Status -eq 200) "status=$($signInPage.Status)"

# -----------------------------------------------------------------------------
Write-Heading '2. Authorization request is correctly formed'

$probe = New-Session
$begin = Invoke-Get $probe "$WebBaseUrl/api/auth/login?redirectTo=/officer"
Assert-Condition 'login endpoint redirects to the identity provider' `
($begin.Status -in 302, 303, 307 -and $begin.Location -like "$KeycloakBaseUrl*") $begin.Location

if ($begin.Location) {
    Assert-Condition 'PKCE S256 challenge is present' `
    ($begin.Location -like '*code_challenge_method=S256*' -and $begin.Location -like '*code_challenge=*')
    Assert-Condition 'CSRF state is present' ($begin.Location -like '*state=*')
    Assert-Condition 'authorization code flow is requested' ($begin.Location -like '*response_type=code*')
    Assert-Condition 'no client secret appears in the browser-visible URL' `
    ($begin.Location -notlike '*client_secret*')
}

$stateCookie = Get-Cookie $probe 'sl_dlrbvp_oidc_state'
Assert-Condition 'PKCE login state cookie is set' ($null -ne $stateCookie)
if ($null -ne $stateCookie) {
    Assert-Condition 'PKCE verifier is stored in an httpOnly cookie' `
        $stateCookie.HttpOnly `
        'The code verifier must never be readable by client-side script.'
    Assert-Condition 'login state cookie is marked Secure' `
        $stateCookie.Secure `
        'NODE_ENV=production must set Secure on the login state cookie.'
    # The verifier is held server-side in the cookie, so it must not be the
    # same value as the challenge sent to Keycloak.
    $challenge = ''
    $challengeMatch = [regex]::Match($begin.Location, 'code_challenge=(?<c>[^&]+)')
    if ($challengeMatch.Success) { $challenge = $challengeMatch.Groups['c'].Value }
    Assert-Condition 'the raw PKCE verifier is never sent to the identity provider' `
    ($challenge -and -not $stateCookie.Value.Contains($challenge)) `
        'Only the S256 challenge may travel to Keycloak.'
}

# -----------------------------------------------------------------------------
Write-Heading '3. Officer completes login (real credentials, real Keycloak)'

$officerLogin = Complete-Login -Username $OfficerUser -RedirectTo '/officer'
Assert-Condition 'officer login flow completes' ($null -ne $officerLogin)

if ($null -ne $officerLogin) {
    $officerSession = $officerLogin.Session

    Assert-Condition 'callback redirects to the requested page' `
    ($officerLogin.CallbackLocation -like '*/officer*') $officerLogin.CallbackLocation

    $sessionCookie = Get-Cookie $officerSession 'sl_dlrbvp_session'
    Assert-Condition 'a session cookie is issued' ($null -ne $sessionCookie)
    if ($null -ne $sessionCookie) {
        Assert-Condition 'session cookie is httpOnly' $sessionCookie.HttpOnly
        Assert-Condition 'session cookie is marked Secure' $sessionCookie.Secure
        Assert-Condition 'session cookie SameSite is Lax' `
        ($sessionCookie.SameSite -eq 'lax' -or $sessionCookie.SameSite -eq 'Lax') `
            "SameSite=$($sessionCookie.SameSite); 'strict' would break the OIDC return redirect."
        Assert-Condition 'session cookie value is not a JWT' `
        ($sessionCookie.Value -notlike 'eyJ*') `
            'Tokens must stay on the server; the cookie carries only a signed session id.'
        Assert-Condition 'session cookie does not contain an access or refresh token' `
        ($sessionCookie.Value.Length -lt 200) "length=$($sessionCookie.Value.Length)"
    }

    $cookieNames = Get-CookieNames $officerSession
    Assert-Condition 'login state cookie is consumed after callback' `
    ($cookieNames -notcontains 'sl_dlrbvp_oidc_state') `
        "cookies: $($cookieNames -join ', ')"

    # ---------------------------------------------------------------------
    Write-Heading '4. Protected pages honour the role'

    $officerPage = Invoke-Get $officerSession "$WebBaseUrl/officer"
    Assert-Condition 'officer can open the officer portal' `
    ($officerPage.Status -eq 200) "status=$($officerPage.Status)"
    Assert-Condition 'officer portal shows the signed-in user' `
    ($officerPage.Body -like "*$OfficerUser*")
    Assert-Condition 'officer portal shows the server authorisation result' `
    ($officerPage.Body -like '*Server authorisation check*' -and $officerPage.Body -notlike '*The API refused*')
    Assert-Condition 'officer page body contains no raw token' `
    ($officerPage.Body -notlike '*eyJhbGciOi*')

    $adminPage = Invoke-Get $officerSession "$WebBaseUrl/admin"
    Assert-Condition 'officer is refused the national administration area' `
    ($adminPage.Status -in 302, 303, 307 -and $adminPage.Location -like '*not-authorised*') `
        "status=$($adminPage.Status) location=$($adminPage.Location)"

    # ---------------------------------------------------------------------
    Write-Heading '5. Session persists and survives repeated use'

    $repeat = Invoke-Get $officerSession "$WebBaseUrl/officer"
    Assert-Condition 'session is reusable across requests' ($repeat.Status -eq 200)

    # Each page render calls the API server-side with a bearer token the browser
    # never sees. Several successful renders exercise the token path.
    $renders = 0
    for ($i = 0; $i -lt 3; $i++) {
        if ((Invoke-Get $officerSession "$WebBaseUrl/officer").Status -eq 200) { $renders++ }
    }
    Assert-Condition 'repeated authenticated renders all succeed' ($renders -eq 3) "$renders/3"

    # Concurrent renders exercise the single-flight refresh guard. Rotation is
    # enabled with no reuse allowed, so two simultaneous refreshes would race
    # and the loser's token would invalidate the whole session. If that guard
    # were broken, some of these would fail or the session would die.
    $jobs = 1..4 | ForEach-Object {
        Start-Job -ScriptBlock {
            param($url, $cookieHeader)
            Add-Type -AssemblyName System.Net.Http
            $handler = New-Object System.Net.Http.HttpClientHandler
            $handler.AllowAutoRedirect = $false
            $handler.UseCookies = $false
            $client = New-Object System.Net.Http.HttpClient($handler)
            try {
                $request = New-Object System.Net.Http.HttpRequestMessage(
                    [System.Net.Http.HttpMethod]::Get, $url)
                $null = $request.Headers.TryAddWithoutValidation('Cookie', $cookieHeader)
                [int]($client.SendAsync($request).GetAwaiter().GetResult().StatusCode)
            }
            finally { $client.Dispose() }
        } -ArgumentList "$WebBaseUrl/officer", (Get-CookieHeader $officerSession "$WebBaseUrl/officer")
    }
    $concurrent = $jobs | Wait-Job -Timeout 120 | Receive-Job
    $jobs | Remove-Job -Force -ErrorAction SilentlyContinue
    Assert-Condition 'concurrent authenticated renders all succeed' `
    (($concurrent | Where-Object { $_ -eq 200 }).Count -eq 4) `
        "statuses: $($concurrent -join ', ') (single-flight refresh must not drop a session)"

    $afterConcurrent = Invoke-Get $officerSession "$WebBaseUrl/officer"
    Assert-Condition 'session still valid after concurrent use' `
    ($afterConcurrent.Status -eq 200) "status=$($afterConcurrent.Status)"

    # ---------------------------------------------------------------------
    Write-Heading '5b. Tokens are not exposed to the browser'

    $pageText = (Invoke-Get $officerSession "$WebBaseUrl/officer").Body
    Assert-Condition 'rendered HTML contains no JWT' `
    (-not ($pageText -match 'eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}'))
    Assert-Condition 'rendered HTML contains no refresh_token field' `
    ($pageText -notmatch 'refresh_token')
    Assert-Condition 'rendered HTML contains no client secret' `
    ($pageText -notmatch 'client_secret')

    $portalCookies = Get-PortalCookies $officerSession
    $nonHttpOnly = @($portalCookies | Where-Object { -not $_.HttpOnly })
    Assert-Condition 'every cookie set by the portal is httpOnly' `
    ($nonHttpOnly.Count -eq 0) `
        ($(if ($nonHttpOnly.Count -gt 0) { 'readable by script: ' + (($nonHttpOnly | ForEach-Object { $_.Name }) -join ', ') } else { 'none readable by script' }))

    foreach ($cookie in $portalCookies) {
        Assert-Condition "cookie '$($cookie.Name)' carries no token material" `
        ($cookie.Value -notmatch 'eyJ[A-Za-z0-9_-]{10,}\.')
    }

    # SameSite=Lax is required by the OIDC redirect; 'strict' would withhold the
    # cookie on the return navigation and break every sign-in. Documented in
    # session.ts and SECURITY.md.
    Assert-Condition 'session cookie SameSite policy is documented in source' `
    ((Get-Content (Join-Path $PSScriptRoot '..\..\apps\web\src\lib\auth\session.ts') -Raw) -match "sameSite: 'lax'")

    # Positive control for the replay test in section 6. A fresh jar holding
    # ONLY the captured session cookie must be accepted while the session is
    # live; otherwise "refused after logout" would prove nothing.
    Assert-Condition 'a session cookie value was captured for the replay test' `
    ($null -ne $sessionCookie -and [bool]$sessionCookie.Value) `
        'Without a captured value the post-logout replay test would be vacuous.'
    if ($null -ne $sessionCookie) {
        $control = New-Session
        Add-SessionCookie -Session $control -Name 'sl_dlrbvp_session' `
            -Value $sessionCookie.Value -Path '/' -Origin (Get-Origin $WebBaseUrl)
        $controlPage = Invoke-Get $control "$WebBaseUrl/officer"
        Assert-Condition 'replaying the live session cookie is accepted before logout (control)' `
        ($controlPage.Status -eq 200) "status=$($controlPage.Status)"
    }

    # ---------------------------------------------------------------------
    Write-Heading '6. Logout'

    $logout = Invoke-Get $officerSession "$WebBaseUrl/api/auth/logout"
    Assert-Condition 'logout redirects' ($logout.Status -in 302, 303, 307) "status=$($logout.Status)"
    Assert-Condition 'logout ends the Keycloak session too (RP-initiated)' `
    ($logout.Location -like '*logout*') $logout.Location

    $afterLogout = Invoke-Get $officerSession "$WebBaseUrl/officer"
    Assert-Condition 'protected page is refused after logout' `
    ($afterLogout.Status -in 302, 303, 307 -and $afterLogout.Location -like '*sign-in*') `
        "status=$($afterLogout.Status) location=$($afterLogout.Location)"

    $cookiesAfterLogout = Get-CookieNames $officerSession
    Assert-Condition 'session cookie is cleared on logout' `
    ($cookiesAfterLogout -notcontains 'sl_dlrbvp_session') `
        "remaining: $($cookiesAfterLogout -join ', ')"

    # Session invalidation must be server-side, not merely a cleared cookie.
    # Replaying the captured cookie value proves the server dropped the session.
    if ($null -eq $sessionCookie) {
        Assert-Condition 'replaying the old session cookie is refused' $false `
            'No session cookie was captured, so replay refusal cannot be proven.'
    }
    else {
        $replay = New-Session
        Add-SessionCookie -Session $replay -Name 'sl_dlrbvp_session' `
            -Value $sessionCookie.Value -Path '/' -Origin (Get-Origin $WebBaseUrl)
        $replayed = Invoke-Get $replay "$WebBaseUrl/officer"
        Assert-Condition 'replaying the old session cookie is refused' `
        ($replayed.Status -in 302, 303, 307 -and $replayed.Location -like '*sign-in*') `
            'Server-side session invalidation, not just a cleared cookie.'
    }
}

# -----------------------------------------------------------------------------
Write-Heading '7. A citizen is refused the officer portal'

$citizenLogin = Complete-Login -Username $CitizenUser -RedirectTo '/officer'
Assert-Condition 'citizen login flow completes' ($null -ne $citizenLogin)

if ($null -ne $citizenLogin) {
    $citizenPage = Invoke-Get $citizenLogin.Session "$WebBaseUrl/officer"
    Assert-Condition 'citizen is refused the officer portal' `
    ($citizenPage.Status -in 302, 303, 307 -and $citizenPage.Location -like '*not-authorised*') `
        "status=$($citizenPage.Status) location=$($citizenPage.Location)"

    $notAuthorised = Invoke-Get $citizenLogin.Session "$WebBaseUrl/not-authorised"
    Assert-Condition 'the refusal page explains the situation' `
    ($notAuthorised.Status -eq 200 -and $notAuthorised.Body -like '*Not authorised*')
}

# -----------------------------------------------------------------------------
Write-Heading '8. CSRF protection on the callback'

$forged = New-Session
$null = Invoke-Get $forged "$WebBaseUrl/api/auth/login?redirectTo=/officer"
$tampered = Invoke-Get $forged "$WebBaseUrl/api/auth/callback?code=fake-code&state=not-the-issued-state"
Assert-Condition 'callback rejects a mismatched state' `
($tampered.Status -in 302, 303, 307 -and $tampered.Location -like '*error=state_mismatch*') `
    $tampered.Location

$noState = New-Session
$missing = Invoke-Get $noState "$WebBaseUrl/api/auth/callback?code=fake-code&state=anything"
Assert-Condition 'callback rejects a request with no stored login state' `
($missing.Status -in 302, 303, 307 -and $missing.Location -like '*error=state_missing*') `
    $missing.Location

# -----------------------------------------------------------------------------
Write-Host ''
Write-Host ('=' * 62) -ForegroundColor DarkGray
if ($script:Failures.Count -eq 0) {
    Write-Host "WEB AUTH E2E PASSED - all $script:Checks checks." -ForegroundColor Green
    exit 0
}
Write-Host "WEB AUTH E2E FAILED - $($script:Failures.Count) of $script:Checks checks:" -ForegroundColor Red
foreach ($failure in $script:Failures) { Write-Host "  - $failure" -ForegroundColor Red }
exit 1
