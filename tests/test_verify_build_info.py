#!/usr/bin/env python3
import hashlib, json, os, tempfile
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parents[1] / "tools"))
from verify_build_info import verify

sha = lambda b: hashlib.sha256(b).hexdigest()
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "js").mkdir()
    (root / "data" / "regions" / "r").mkdir(parents=True)
    js = b"console.log(1)\n"
    (root / "js" / "app.js").write_bytes(js)
    blob = b"abcdefghij"
    (root / "data" / "regions" / "r" / "tiles.bin").write_bytes(blob)
    (root / "data" / "build-info.json").write_text(json.dumps({
        "runtimeJs": {"app.js": {"sha256": sha(js), "bytes": len(js)}}
    }), encoding="utf-8")
    (root / "data" / "catalog.json").write_text(json.dumps({
        "regions": {"r": {"files": [{
            "name": "tiles.bin", "bytes": len(blob), "sha256": sha(blob),
            "sha256ChunkBytes": 4, "sha256Chunks": [sha(blob[:4]), sha(blob[4:8]), sha(blob[8:])]
        }]}}
    }), encoding="utf-8")
    assert verify(root) == []
    (root / "js" / "app.js").write_bytes(b"console.log(2)\n")
    assert any("differs from build-info" in x for x in verify(root))
    (root / "js" / "app.js").write_bytes(js)
    os.chmod(root / "js" / "app.js", 0o600)
    assert any("not world-readable" in x for x in verify(root))
    os.chmod(root / "js" / "app.js", 0o644)
    (root / "js" / "extra.js").write_text("1", encoding="utf-8")
    assert any("not listed in build-info" in x for x in verify(root))
print("PASS: build-info verifier catches JS drift, unlisted JS, PMTiles chunk mismatch and unreadable files")
