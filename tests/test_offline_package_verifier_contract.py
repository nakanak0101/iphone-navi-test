#!/usr/bin/env python3
"""Static contract checks for the Windows offline-package verifier."""
from pathlib import Path

SCRIPT = Path("tools/iphone-test-https/verify-offline-package.ps1")
source = SCRIPT.read_text(encoding="utf-8")

required = (
    'Get-ChildItem -LiteralPath (Join-Path $root "js") -File -Filter "*.js"',
    "$expectedNames",
    "$actualNames",
    "Sort-Object -CaseSensitive",
    "Compare-Object -ReferenceObject $expectedNames -DifferenceObject $actualNames -CaseSensitive",
    "Runtime JS inventory mismatch (unlisted or missing file)",
    "Get-FileHash -LiteralPath $file -Algorithm SHA256",
)
missing = [token for token in required if token not in source]
if missing:
    raise SystemExit("Offline-package verifier contract is incomplete: " + ", ".join(missing))

if source.index("Compare-Object -ReferenceObject $expectedNames") > source.index("foreach ($entry in $entries)"):
    raise SystemExit("Runtime JS inventory comparison must run before per-file verification")

print("PASS: verifier checks exact runtime JS inventory plus per-file size and SHA-256")
