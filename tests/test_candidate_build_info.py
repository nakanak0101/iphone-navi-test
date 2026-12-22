#!/usr/bin/env python3
import hashlib, importlib.util, json, tempfile
from pathlib import Path
MODULE = Path(__file__).parents[1] / "tools" / "regenerate_candidate_build_info.py"
spec = importlib.util.spec_from_file_location("candidate_build_info", MODULE)
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp); (root / "js").mkdir(); (root / "data").mkdir()
    (root / "js" / "app.js").write_text("console.log('candidate')\n", encoding="utf-8")
    old_hash = hashlib.sha256(b"old").hexdigest()
    (root / "data" / "build-info.json").write_text(json.dumps({
        "schemaVersion": 1, "sourceCommit": "parent-source", "createdAtUtc": "old",
        "runtimeJs": {"app.js": {"bytes": 3, "sha256": old_hash}}
    }), encoding="utf-8")
    report = mod.regenerate(root, "50750915307", "abcdef123")
    info = json.loads((root / "data" / "build-info.json").read_text(encoding="utf-8"))
    app = root / "js" / "app.js"
    assert info["runtimeJs"]["app.js"]["bytes"] == app.stat().st_size
    assert info["runtimeJs"]["app.js"]["sha256"] == hashlib.sha256(app.read_bytes()).hexdigest()
    assert info["sourceCommit"] == "parent-source"
    assert info["derivedCandidate"]["sourceWorkflowRunId"] == "50750915307"
    assert info["derivedCandidate"]["patchCommit"] == "abcdef123"
    assert report["changed"]["app.js"]["before"]["sha256"] == old_hash
print("PASS: candidate build-info hashes are regenerated after patch; parent source commit is retained")
