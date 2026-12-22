#!/usr/bin/env python3
"""Report directed strongly-connected components from a NAVICSR1 CSR file.

Usage:
  csr_connectivity_report.py graph.csr graph.csr.json [--anchors anchors.json]
      [--out report.json] [--write-bitset largest-scc.bin]

The bitset uses little bit order: bit i of byte (i >> 3) is node i membership
in the largest strongly-connected component. This is an experiment/reporting
tool only; it does not alter the production router or CSR default.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components


def section(buf, manifest: dict, name: str, dtype: str) -> np.ndarray:
    try:
        entry = manifest["sections"][name]
        offset, size = int(entry["offset"]), int(entry["bytes"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("missing or invalid CSR section: " + name) from error
    if offset < 0 or size < 0 or offset + size > len(buf):
        raise ValueError("CSR section lies outside file: " + name)
    return np.frombuffer(buf[offset:offset + size], dtype=dtype)


def analyse(csr_path: Path, manifest: dict):
    buf = np.memmap(csr_path, dtype=np.uint8, mode="r")
    n, m = int(manifest["nodes"]), int(manifest["directedEdges"])
    if n <= 0 or m < 0:
        raise ValueError("node and edge counts are invalid")
    offsets = section(buf, manifest, "node_edge_offsets", "<u4").astype(np.int64)
    targets = section(buf, manifest, "edge_target", "<u4").astype(np.int64)
    if len(offsets) != n + 1 or len(targets) != m or offsets[0] != 0 or offsets[-1] != m:
        raise ValueError("CSR sections are inconsistent with manifest counts")
    if (targets >= n).any() or (np.diff(offsets) < 0).any() or (offsets > m).any():
        raise ValueError("CSR offsets or edge targets are out of range")
    sources = np.repeat(np.arange(n, dtype=np.int64), np.diff(offsets))
    graph = csr_matrix((np.ones(m, dtype=np.uint8), (sources, targets)), shape=(n, n))
    count, labels = connected_components(graph, directed=True, connection="strong")
    sizes = np.bincount(labels, minlength=count)
    main_id = int(sizes.argmax())
    return n, m, count, labels, sizes, main_id


def build_report(csr_path: Path, manifest: dict, anchors: dict | None = None,
                 bitset_path: Path | None = None) -> dict:
    n, m, count, labels, sizes, main_id = analyse(csr_path, manifest)
    in_main = labels == main_id
    report = {
        "nodes": n,
        "directedEdges": m,
        "stronglyConnectedComponents": int(count),
        "largestComponentNodes": int(sizes[main_id]),
        "largestComponentPercent": round(100 * int(sizes[main_id]) / n, 3),
        "nodesOutsideLargest": int(n - int(sizes[main_id])),
        "outsideLargestPercent": round(100 * (n - int(sizes[main_id])) / n, 3),
        "singletonComponents": int((sizes == 1).sum()),
        "otherComponentsWith100PlusNodes": int(((sizes >= 100) & (np.arange(count) != main_id)).sum()),
        "note": "includes components caused by region clipping and genuinely isolated/private roads; SCC membership is diagnostic, not legal-access proof",
    }
    if anchors is not None:
        rows = []
        for anchor in anchors.get("anchors", []):
            if "nodeIndex" not in anchor:
                continue
            index = int(anchor["nodeIndex"])
            if index < 0 or index >= n:
                raise ValueError("anchor nodeIndex is outside graph: " + str(anchor.get("id")))
            rows.append({"id": anchor.get("id"), "name": anchor.get("name"),
                         "nodeIndex": index, "inLargestComponent": bool(in_main[index])})
        report["anchors"] = {
            "checked": len(rows),
            "outsideLargest": [row for row in rows if not row["inLargestComponent"]]
        }
    if bitset_path is not None:
        packed = np.packbits(in_main.astype(np.uint8), bitorder="little").tobytes()
        bitset_path.parent.mkdir(parents=True, exist_ok=True)
        bitset_path.write_bytes(packed)
        report["bitset"] = {
            "file": bitset_path.name,
            "bytes": len(packed),
            "bitOrder": "little (bit i of byte i>>3)",
            "sha256": hashlib.sha256(packed).hexdigest()
        }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csr", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--anchors", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--write-bitset", type=Path)
    args = parser.parse_args()
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        anchor_data = json.loads(args.anchors.read_text(encoding="utf-8")) if args.anchors else None
        report = build_report(args.csr, manifest, anchor_data, args.write_bitset)
    except (OSError, ValueError, json.JSONDecodeError, KeyError) as error:
        raise SystemExit(str(error)) from error
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
