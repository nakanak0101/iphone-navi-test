#!/usr/bin/env python3
from __future__ import annotations

import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_pmtiles_chunk_verification_patch import patch_app_dir  # noqa: E402


def main() -> None:
    archive = ROOT / "iphone_navi_v1_6.zip"
    with tempfile.TemporaryDirectory(prefix="navi-pmtiles-chunk-test-") as temp:
        target = Path(temp)
        with zipfile.ZipFile(archive) as package:
            package.extractall(target)
        app_dir = target / "iphone_navi_v1_6"
        path = app_dir / "js" / "data-manager.js"
        original = path.read_text(encoding="utf-8")

        assert patch_app_dir(app_dir), "first patch must modify data-manager.js"
        patched = path.read_text(encoding="utf-8")
        assert "async function verifyPMTilesChunks(blob, file, signal, onProgress = () => {})" in patched
        assert "blob.slice(start, end).arrayBuffer()" in patched
        assert "file.sha256ChunkBytes" in patched and "file.sha256Chunks" in patched
        assert "window.__NAVI_PM_CHUNK_VERIFY__ = verifyPMTilesChunks" in patched
        assert "const isPMTiles = file.name?.toLowerCase().endsWith(\".pmtiles\") === true;" in patched
        pm_start = patched.index("if (isPMTiles) {", patched.index("const isPMTiles ="))
        pm_end = patched.index("} else if (file.sha256)", pm_start)
        assert "blob.arrayBuffer()" not in patched[pm_start:pm_end], "PMTiles branch must not allocate a full-file ArrayBuffer"
        assert "crypto.subtle.digest(\"SHA-256\",await blob.arrayBuffer())" in patched, "small compressed JSON hashes remain supported"
        assert patch_app_dir(app_dir) is False, "patch must be idempotent"
        assert path.read_text(encoding="utf-8") == patched
        assert original != patched
        print("PASS: PMTiles verifier patch applies to the real V1.6.1 archive and avoids full-archive ArrayBuffer hashing")


if __name__ == "__main__":
    main()
