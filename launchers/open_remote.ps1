<#
.SYNOPSIS
  Open the remote (multi-user server) sign-in page or its Admin console in the default browser.

.DESCRIPTION
  -Role user   opens <origin>/login               (the sign-in page every person uses)
  -Role admin  opens <origin>/gateway/admin       (the Admin console; sign in as an admin, you land on it)
  The origin is the server's https address, for example https://NODE.ts.net:8443 (no path). It is taken from, in order:
    1. -Origin
    2. the RETIREMENT_REMOTE_ORIGIN environment variable
    3. local_state\remote_origin.txt (first line; written the first time you type one below)
    4. the --public-origin in ..\Server\state\gateway.json (beside this checkout), when this PC is the server and
       the account may read it
    5. a prompt (the answer is saved to local_state\remote_origin.txt)
  -Reset skips 3 and 4 and asks again, saving the new answer: use it when the saved address is wrong (the
  "Retirement Planner - Change Server Address" shortcut runs it).
  Only an https:// origin is accepted. Nothing is sent anywhere by this script except the browser opening the page.

.EXAMPLE
  .\open_remote.ps1 -Role user
  .\open_remote.ps1 -Role admin -Origin https://examplepc.tailnet.ts.net:8443
  .\open_remote.ps1 -Role user -Reset
#>
param(
    [Parameter(Mandatory = $true)][ValidateSet("user", "admin")][string]$Role,
    [string]$Origin = "",
    [switch]$Reset
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$ResetHint = "To enter a different address, use the 'Retirement Planner - Change Server Address' shortcut or run open_remote.ps1 -Reset."
$SavedFile = Join-Path $RepoRoot "local_state\remote_origin.txt"
$GatewayConfig = Join-Path (Split-Path $RepoRoot) "Server\state\gateway.json"

function Read-OriginFromGatewayConfig {
    # The server's state folder is closed to ordinary accounts, where even Test-Path throws.
    try {
        if (-not (Test-Path $GatewayConfig)) { return "" }
        $argv = (Get-Content $GatewayConfig -Raw | ConvertFrom-Json).argv
        $i = [array]::IndexOf($argv, "--public-origin")
        if ($i -ge 0 -and $i + 1 -lt $argv.Count) { return [string]$argv[$i + 1] }
    } catch { }
    return ""
}

function ConvertTo-Origin([string]$Text) {
    $t = $Text.Trim().TrimEnd("/")
    if ($t -notmatch '^https://[A-Za-z0-9.-]+(:\d{1,5})?$') {
        throw "Not a usable origin: '$Text'. Use the server's https address without a path, e.g. https://NODE.ts.net:8443"
    }
    return $t
}

$prompted = $false
$fromSaved = $false
if (-not $Origin) { $Origin = $env:RETIREMENT_REMOTE_ORIGIN }
if (-not $Origin -and -not $Reset -and (Test-Path $SavedFile)) {
    $Origin = (Get-Content $SavedFile -TotalCount 1)
    $fromSaved = $true
}
if (-not $Origin -and -not $Reset) { $Origin = Read-OriginFromGatewayConfig }
if (-not $Origin) {
    $Origin = Read-Host "Remote server address (https://NODE.ts.net:8443)"
    $prompted = $true
}
try {
    $Origin = ConvertTo-Origin $Origin
} catch {
    if ($fromSaved) { throw "$($_.Exception.Message) It was read from $SavedFile. $ResetHint" }
    throw
}
if ($prompted) {
    New-Item -ItemType Directory -Force (Split-Path $SavedFile) | Out-Null
    Set-Content -Path $SavedFile -Value $Origin -Encoding ascii
    Write-Host "Saved to $SavedFile"
}

$path = if ($Role -eq "admin") { "/gateway/admin" } else { "/login" }
$url = "$Origin$path"
Write-Host "Opening $url"
if ($fromSaved) { Write-Host "Server address saved in $SavedFile. $ResetHint" }
Start-Process $url
