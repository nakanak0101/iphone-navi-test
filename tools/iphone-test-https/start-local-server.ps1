# Serve the extracted package on loopback with HTTP byte-range support for PMTiles.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$PackageDir,

    [ValidateRange(1024, 65535)]
    [int]$Port = 8080
)

$ErrorActionPreference = "Stop"

$package = Get-Item -LiteralPath $PackageDir
if (-not $package.PSIsContainer) {
    throw "PackageDir must be an extracted directory: $PackageDir"
}
$root = $package.FullName

$requiredFiles = @(
    "index.html",
    "manifest.webmanifest",
    "sw.js",
    "js/app.js",
    "data/catalog.json",
    "vendor/maplibre-gl.js",
    "vendor/pmtiles.js"
)
$missing = @(
    $requiredFiles | Where-Object {
        -not (Test-Path -LiteralPath (Join-Path $root $_) -PathType Leaf)
    }
)
if ($missing.Count -gt 0) {
    throw ("The directory does not look like an extracted Chiba package. Missing: " + ($missing -join ", "))
}

$serverScript = Join-Path $PSScriptRoot "range_static_server.py"
if (-not (Test-Path -LiteralPath $serverScript -PathType Leaf)) {
    throw "Range-capable test server is missing: $serverScript"
}

# Fail rather than accidentally forwarding an unrelated service on this port.
$probe = [System.Net.Sockets.TcpClient]::new()
try {
    $probe.Connect("127.0.0.1", $Port)
    throw "Port $Port is already accepting connections. Stop that process or choose another port."
}
catch [System.Net.Sockets.SocketException] {
    # Expected: no listener is present.
}
finally {
    $probe.Dispose()
}

$python = Get-Command -Name "python" -ErrorAction SilentlyContinue
if ($null -ne $python) {
    Write-Host "Serving the extracted package at http://127.0.0.1:$Port/"
    Write-Host "Supports HTTP Range (206 Partial Content) for PMTiles; bound to loopback only."
    Write-Host "Press Ctrl+C to stop."
    & $python.Source $serverScript --port $Port --directory $root
    exit $LASTEXITCODE
}

$pyLauncher = Get-Command -Name "py" -ErrorAction SilentlyContinue
if ($null -ne $pyLauncher) {
    Write-Host "Serving the extracted package at http://127.0.0.1:$Port/"
    Write-Host "Supports HTTP Range (206 Partial Content) for PMTiles; bound to loopback only."
    Write-Host "Press Ctrl+C to stop."
    & $pyLauncher.Source -3 $serverScript --port $Port --directory $root
    exit $LASTEXITCODE
}

throw "Python 3 was not found. Install Python 3, then reopen PowerShell."
