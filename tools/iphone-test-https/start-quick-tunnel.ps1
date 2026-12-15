# Start an email-protected temporary Cloudflare Quick Tunnel to the loopback-only test server.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$AllowedEmail,

    [ValidateRange(1024, 65535)]
    [int]$Port = 8080
)

$ErrorActionPreference = "Stop"

try {
    $mailAddress = [System.Net.Mail.MailAddress]::new($AllowedEmail.Trim())
    if ($mailAddress.Address -ne $AllowedEmail.Trim()) {
        throw "Enter one complete email address."
    }
}
catch {
    throw "AllowedEmail is not a valid single email address."
}

$cloudflared = Get-Command -Name "cloudflared" -ErrorAction SilentlyContinue
if ($null -eq $cloudflared) {
    throw "cloudflared was not found in PATH. Install it from the official Cloudflare downloads page, then reopen PowerShell."
}

$versionText = (& $cloudflared.Source --version 2>&1 | Out-String)
$versionMatch = [regex]::Match($versionText, "(\d+\.\d+\.\d+)")
if (-not $versionMatch.Success) {
    throw "Could not read cloudflared version. Output was: $versionText"
}
$installedVersion = [version]$versionMatch.Groups[1].Value
$minimumVersion = [version]"2026.9.2"
if ($installedVersion -lt $minimumVersion) {
    throw "Email protection needs cloudflared 2026.9.2 or later. Detected: $installedVersion. Update cloudflared; this script will not start an unprotected tunnel."
}

# Confirm the intended local server is listening before exposing it through the tunnel.
$probe = [System.Net.Sockets.TcpClient]::new()
try {
    $probe.Connect("127.0.0.1", $Port)
}
catch {
    throw "No local test server is listening at 127.0.0.1:$Port. Start start-local-server.ps1 in another PowerShell window first."
}
finally {
    $probe.Dispose()
}

Write-Host "Starting an email-protected Quick Tunnel to http://127.0.0.1:$Port/"
Write-Host "Only the allowed email address can pass the Cloudflare email check."
Write-Host "Open the https://*.trycloudflare.com URL printed below on the iPhone."
Write-Host "Press Ctrl+C to stop the tunnel."
& $cloudflared.Source tunnel --url "http://127.0.0.1:$Port" --allowed-mail $mailAddress.Address
exit $LASTEXITCODE
