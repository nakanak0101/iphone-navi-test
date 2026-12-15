[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$PackageDir
)

$ErrorActionPreference = "Stop"

function Fail([string]$Message) {
    Write-Error $Message
    exit 1
}

try {
    $rootItem = Get-Item -LiteralPath $PackageDir -ErrorAction Stop
    if (-not $rootItem.PSIsContainer) {
        Fail "PackageDir must be an extracted package directory."
    }
    $root = $rootItem.FullName

    $requiredPaths = @(
        "index.html",
        "manifest.webmanifest",
        "sw.js",
        "js",
        "css",
        "vendor",
        "assets",
        "data/catalog.json",
        "data/build-info.json"
    )
    foreach ($relative in $requiredPaths) {
        $path = Join-Path $root $relative
        if (-not (Test-Path -LiteralPath $path)) {
            Fail "Required package entry is missing: $relative"
        }
    }

    $catalogPath = Join-Path $root "data/catalog.json"
    $catalog = Get-Content -LiteralPath $catalogPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($null -eq $catalog.regions -or $null -eq $catalog.regions.chiba) {
        Fail "Catalog does not contain the Chiba region."
    }

    $buildInfoPath = Join-Path $root "data/build-info.json"
    $buildInfo = Get-Content -LiteralPath $buildInfoPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($buildInfo.schemaVersion -ne 1) {
        Fail "Unsupported build-info schemaVersion. Expected 1."
    }
    if ([string]$buildInfo.sourceCommit -notmatch '^[0-9a-fA-F]{40}$') {
        Fail "build-info.json does not contain a valid 40-character sourceCommit."
    }
    if ([string]$buildInfo.workflowRunId -notmatch '^\d+$') {
        Fail "build-info.json does not contain a numeric workflowRunId."
    }
    if ([string]$buildInfo.runAttempt -notmatch '^\d+$') {
        Fail "build-info.json does not contain a numeric runAttempt."
    }

    $entries = @($buildInfo.runtimeJs.PSObject.Properties)
    if ($entries.Count -eq 0) {
        Fail "build-info.json runtimeJs list is empty."
    }

    # The build-info manifest must describe the complete top-level js/*.js set.
    # Checking only listed files would miss an omitted or unexpected runtime file.
    $expectedNames = @(
        $entries |
            ForEach-Object { [string]$_.Name } |
            Sort-Object -CaseSensitive
    )
    $actualNames = @(
        Get-ChildItem -LiteralPath (Join-Path $root "js") -File -Filter "*.js" |
            ForEach-Object { $_.Name } |
            Sort-Object -CaseSensitive
    )
    $inventoryDifference = @(
        Compare-Object -ReferenceObject $expectedNames -DifferenceObject $actualNames -CaseSensitive
    )
    if ($inventoryDifference.Count -gt 0) {
        $details = ($inventoryDifference | ForEach-Object {
            "$($_.SideIndicator) $($_.InputObject)"
        }) -join "; "
        Fail "Runtime JS inventory mismatch (unlisted or missing file): $details"
    }

    $verified = 0
    foreach ($entry in $entries) {
        $name = [string]$entry.Name
        if ([IO.Path]::GetFileName($name) -ne $name -or $name -notmatch '\.js$') {
            Fail "Unsafe runtime JS entry name: $name"
        }

        $file = Join-Path (Join-Path $root "js") $name
        if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
            Fail "Runtime JS file is missing: js/$name"
        }

        $item = Get-Item -LiteralPath $file
        $expectedBytes = [long]$entry.Value.bytes
        if ($item.Length -ne $expectedBytes) {
            Fail "Runtime JS size mismatch: js/$name (expected $expectedBytes, got $($item.Length))"
        }

        $actualHash = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()
        $expectedHash = ([string]$entry.Value.sha256).ToLowerInvariant()
        if ($expectedHash -notmatch '^[0-9a-f]{64}$' -or $actualHash -ne $expectedHash) {
            Fail "Runtime JS SHA-256 mismatch: js/$name"
        }
        $verified++
    }

    Write-Host "PASS: Chiba package structure, provenance, and runtime JS integrity verified."
    Write-Host "Source commit : $($buildInfo.sourceCommit)"
    Write-Host "Workflow run  : $($buildInfo.workflowRunId) (attempt $($buildInfo.runAttempt))"
    Write-Host "Runtime JS    : $verified file(s) verified"
    Write-Host "Package path  : $root"
    exit 0
}
catch {
    Write-Error $_
    exit 1
}
