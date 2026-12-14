#!/usr/bin/env python3
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from apply_vendor_assets_pin_patch import COMMIT, CHECKSUMS, CHECK_MARKER, patch_text


BASELINE = """#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENDOR="$ROOT/vendor"
ASSETS="$ROOT/assets/protomaps"
mkdir -p "$VENDOR" "$ASSETS"
fetch() { local url="$1" out="$2"; curl -fL --retry 3 --retry-all-errors "$url" -o "$out"; test -s "$out"; }
fetch "https://unpkg.com/maplibre-gl@5.6.2/dist/maplibre-gl.js" "$VENDOR/maplibre-gl.js"
fetch "https://unpkg.com/maplibre-gl@5.6.2/dist/maplibre-gl.css" "$VENDOR/maplibre-gl.css"
fetch "https://unpkg.com/pmtiles@4.3.0/dist/pmtiles.js" "$VENDOR/pmtiles.js"
fetch "https://unpkg.com/@protomaps/basemaps@5.7.2/dist/basemaps.js" "$VENDOR/basemaps.js"
echo "Downloading Protomaps glyph and sprite assets..."
ZIP="${TMPDIR:-/tmp}/basemaps-assets-main.zip"
fetch "https://github.com/protomaps/basemaps-assets/archive/refs/heads/main.zip" "$ZIP"
"""


class VendorAssetPinPatchTests(unittest.TestCase):
    def test_moving_upstream_branch_is_replaced_and_runtime_bytes_are_verified(self):
        patched = patch_text(BASELINE)
        self.assertIn(COMMIT, patched)
        self.assertIn("BASEMAPS_ASSETS_COMMIT", patched)
        self.assertNotIn("archive/refs/heads/main.zip", patched)
        self.assertIn("archive/${BASEMAPS_ASSETS_COMMIT}.zip", patched)
        self.assertIn(CHECK_MARKER, patched)
        self.assertIn("sha256sum --check --strict", patched)
        for path, digest in CHECKSUMS.items():
            self.assertIn(digest + "  " + path, patched)
        self.assertEqual(patch_text(patched), patched)

    def test_partial_checksum_block_fails_closed(self):
        patched = patch_text(BASELINE)
        with self.assertRaises(ValueError):
            patch_text(patched.replace(next(iter(CHECKSUMS.values())), "0" * 64, 1))

    def test_unknown_vendor_script_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_text("#!/usr/bin/env bash\nfetch assets.zip\n")


if __name__ == "__main__":
    unittest.main()
