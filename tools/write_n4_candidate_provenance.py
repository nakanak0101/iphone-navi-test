#!/usr/bin/env python3
"""Write/verify N4 test-candidate provenance after runtime build-info generation."""
from __future__ import annotations
import argparse
import json
import os
import stat
import tempfile
from pathlib import Path

INTEGRATION_BRANCH = "integration/run169-n4-cumulative-device-candidate-20261231"
SOURCE_RUN_ID = "52740415122"
INTEGRATION_HEAD = "1dd8699a8f0d6601426382dceabdccae0bcef0a9"
SOURCE_COMMIT = "2dd82148fcfb3ac4df286d6b32fc0483c91b3d77"
INCLUDED_PRS = [
    {"number": 78, "headCommit": "7398b244575083cb935745389c3d6b4848e9c443"},
    {"number": 79, "headCommit": "d740cf5dde4c870b7b7aa740eeca15a464770e2b"},
    {"number": 81, "headCommit": "e9caae132475a5baa396f4bb97f0f7684bc42794"},
    {"number": 82, "headCommit": "ac9c4b067bf75ea6d470263a8c7d76cccc47ce30"},
    {"number": 83, "headCommit": "c667bbd432d7494949c22949cac44d62810fd715"},
    {"number": 84, "headCommit": "feda075e3714b1fa59bab48aa5d7c195375f11c5"},
    {"number": 85, "headCommit": "3e1c0dd5516b9a106b5f6027eba86bdf792e3d8e"},
    {"number": 86, "headCommit": "2dd82148fcfb3ac4df286d6b32fc0483c91b3d77"},
    {"number": 87, "headCommit": "50bc7394c84526c989b2169dfdb370f2d04df888"},
    {"number": 88, "headCommit": "9bf3214602ddcdd17e6402507e5cf1f8e67f228b"},
    {"number": 89, "headCommit": "2ce0e05edb26ee6abdb5ad56c099682e2fb920d2"},
]
MARKER = "TEST_CANDIDATE_NOT_RELEASE.txt"

def atomic_write(path: Path, data: str) -> None:
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd, temp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(data)
        os.chmod(temp, mode | stat.S_IROTH)
        os.replace(temp, path)
    except Exception:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise

def marker_text() -> str:
    lines = [
        "TEST CANDIDATE ONLY — NOT A RELEASE.",
        "N4 cumulative iPhone device-test candidate. No Pages or Firebase deployment.",
        "integrationBranch=" + INTEGRATION_BRANCH,
        "sourceArtifactRunId=" + SOURCE_RUN_ID,
        "includedPrs:"
    ]
    lines.extend(f"  PR #{item['number']} commit {item['headCommit']}" for item in INCLUDED_PRS)
    lines.extend([
        "",
        "This derived candidate combines independent Draft PR work for device testing.",
        "Do not deploy or merge this package. Its deployability guard must reject it."
    ])
    return "\n".join(lines) + "\n"

def apply(root: Path) -> dict:
    info_path = root / "data/build-info.json"
    if not info_path.is_file():
        raise FileNotFoundError("data/build-info.json missing; run build-info regeneration first")
    info = json.loads(info_path.read_text(encoding="utf-8"))
    if not isinstance(info, dict):
        raise ValueError("build-info.json must contain an object")
    info["integrationBranch"] = INTEGRATION_BRANCH
    info["integrationHead"] = INTEGRATION_HEAD
    info["parentArtifactRunId"] = SOURCE_RUN_ID
    info["sourceCommit"] = SOURCE_COMMIT
    # Retained as a compatibility alias for earlier candidate reports.
    info["sourceArtifactRunId"] = SOURCE_RUN_ID
    info["includedPrs"] = INCLUDED_PRS
    info["derivedCandidate"] = True
    atomic_write(info_path, json.dumps(info, ensure_ascii=False, indent=2) + "\n")
    atomic_write(root / MARKER, marker_text())
    return verify(root)

def verify(root: Path) -> dict:
    info = json.loads((root / "data/build-info.json").read_text(encoding="utf-8"))
    expected = {
        "integrationBranch": INTEGRATION_BRANCH,
        "integrationHead": INTEGRATION_HEAD,
        "parentArtifactRunId": SOURCE_RUN_ID,
        "sourceCommit": SOURCE_COMMIT,
        "sourceArtifactRunId": SOURCE_RUN_ID,
        "includedPrs": INCLUDED_PRS,
        "derivedCandidate": True
    }
    for key, value in expected.items():
        if info.get(key) != value:
            raise ValueError("build-info provenance mismatch: " + key)
    marker_path = root / MARKER
    if not marker_path.is_file():
        raise ValueError(MARKER + " missing")
    actual_marker = marker_path.read_text(encoding="utf-8")
    if actual_marker != marker_text():
        raise ValueError("test-candidate marker does not match includedPrs/integrationBranch")
    return {
        "integrationBranch": INTEGRATION_BRANCH,
        "integrationHead": INTEGRATION_HEAD,
        "parentArtifactRunId": SOURCE_RUN_ID,
        "sourceCommit": SOURCE_COMMIT,
        "sourceArtifactRunId": SOURCE_RUN_ID,
        "includedPrNumbers": [item["number"] for item in INCLUDED_PRS],
        "derivedCandidate": True
    }

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    result = verify(args.app_dir) if args.verify_only else apply(args.app_dir)
    print("PASS: " + json.dumps(result, ensure_ascii=False, sort_keys=True))

if __name__ == "__main__":
    main()
