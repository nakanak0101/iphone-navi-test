#!/usr/bin/env python3
"""Synthetic CSR test: 0<->1<->2 is largest SCC, 2->3 is a sink, 4<->5 is separate."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

TOOL = Path(__file__).parents[1] / "tools" / "csr_connectivity_report.py"
edges = [(0, 1), (1, 0), (1, 2), (2, 1), (2, 3), (4, 5), (5, 4)]
nodes = 6
offsets = np.zeros(nodes + 1, dtype="<u4")
targets = []
for source in range(nodes):
    targets.extend(target for start, target in edges if start == source)
    offsets[source + 1] = len(targets)
offset_bytes = offsets.tobytes()
target_bytes = np.asarray(targets, dtype="<u4").tobytes()

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    csr_file = root / "graph.csr"
    csr_file.write_bytes(b"\0" * 64 + offset_bytes + target_bytes)
    manifest = {
        "nodes": nodes, "directedEdges": len(edges),
        "sections": {
            "node_edge_offsets": {"offset": 64, "bytes": len(offset_bytes)},
            "edge_target": {"offset": 64 + len(offset_bytes), "bytes": len(target_bytes)}
        }
    }
    manifest_file = root / "graph.csr.json"
    manifest_file.write_text(json.dumps(manifest), encoding="utf-8")
    anchor_file = root / "anchors.json"
    anchor_file.write_text(json.dumps({"anchors": [
        {"id": "main", "nodeIndex": 1},
        {"id": "sink", "nodeIndex": 3},
        {"id": "island", "nodeIndex": 4}
    ]}), encoding="utf-8")
    bitset = root / "largest.bin"
    command = [sys.executable, str(TOOL), str(csr_file), str(manifest_file),
               "--anchors", str(anchor_file), "--write-bitset", str(bitset)]
    completed = subprocess.run(command, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report["largestComponentNodes"] == 3, report
    assert report["nodesOutsideLargest"] == 3, report
    assert report["singletonComponents"] == 1, report
    assert report["stronglyConnectedComponents"] == 3, report
    assert [row["id"] for row in report["anchors"]["outsideLargest"]] == ["sink", "island"], report
    assert bitset.read_bytes() == bytes([0b00000111]), bitset.read_bytes()

    # Corrupt manifest must fail closed.
    bad_manifest = dict(manifest)
    bad_manifest["directedEdges"] = 99
    bad_file = root / "bad.json"
    bad_file.write_text(json.dumps(bad_manifest), encoding="utf-8")
    bad = subprocess.run([sys.executable, str(TOOL), str(csr_file), str(bad_file)],
                         capture_output=True, text=True)
    assert bad.returncode != 0, "inconsistent manifest must be refused"

    # Invalid anchor index must fail closed rather than IndexError.
    bad_anchors = root / "bad-anchors.json"
    bad_anchors.write_text(json.dumps({"anchors": [{"id": "outside", "nodeIndex": 99}]}), encoding="utf-8")
    invalid = subprocess.run([sys.executable, str(TOOL), str(csr_file), str(manifest_file),
                              "--anchors", str(bad_anchors)], capture_output=True, text=True)
    assert invalid.returncode != 0, "out-of-range anchor must be refused"

print("PASS: SCC report, anchor classification, little-endian bitset and fail-closed validation")
