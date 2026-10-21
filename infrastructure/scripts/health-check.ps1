<#
.SYNOPSIS
    Windows convenience wrapper for the canonical SL-DLRBVP health check.

.DESCRIPTION
    The checks live ONLY in health_check.py (Python standard library), which is
    the canonical, cross-platform entry point used by `pnpm health` on Windows,
    Linux, WSL and macOS. PowerShell is not required to check repository health.

    This wrapper exists so Windows users can keep typing the familiar command.
    It finds a Python 3 interpreter, forwards the parameters, and returns the
    checker's exit code unchanged. It works on Windows PowerShell 5.1 and
    PowerShell 7.

.EXAMPLE
    powershell.exe -NoProfile -File ./infrastructure/scripts/health-check.ps1
#>
[CmdletBinding()]
param(
    [string] $ApiBaseUrl = 'http://localhost:8000',
    [string] $WebBaseUrl = 'http://localhost:3000',
    [string] $KeycloakBaseUrl = 'http://localhost:9000',
    [string] $ObjectStoreBaseUrl = 'http://localhost:9333',
    [int]    $TimeoutSeconds = 30
)

$checker = Join-Path $PSScriptRoot 'health_check.py'
$forward = @(
    $checker,
    '--api', $ApiBaseUrl,
    '--web', $WebBaseUrl,
    '--keycloak-mgmt', $KeycloakBaseUrl,
    '--objectstore-admin', $ObjectStoreBaseUrl,
    '--timeout', $TimeoutSeconds
)

foreach ($candidate in @(@('python'), @('py', '-3'), @('python3'))) {
    $command = Get-Command $candidate[0] -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if (-not $command) { continue }
    $prefix = @($candidate | Select-Object -Skip 1)
    & $command.Source @prefix -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>$null
    if ($LASTEXITCODE -ne 0) { continue }
    & $command.Source @prefix @forward
    exit $LASTEXITCODE
}

Write-Host 'No Python 3.10+ interpreter found (tried python, py -3, python3).' -ForegroundColor Red
exit 2
