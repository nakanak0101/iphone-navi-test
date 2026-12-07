#!/usr/bin/env python3
"""Estimate fixed-width CSR arrays for a known graph size (not runtime heap)."""
from __future__ import annotations
import argparse
import json


def estimate_bytes(node_count: int, edge_count: int, restricted_node_count: int, restriction_count: int) -> dict:
    values = {
        "coordinates": node_count * 8,
        "offsets": (node_count + 1) * 4,
        "targets": edge_count * 4,
        "distance": edge_count * 4,
        "speed": edge_count * 4,
        "flags": edge_count * 2,
        "edge_way": edge_count * 4,
        "restricted_node_ids": restricted_node_count * 4,
        "restricted_node_offsets": (restricted_node_count + 1) * 4,
        "restriction_from_way": restriction_count * 4,
        "restriction_to_way": restriction_count * 4,
        "restriction_kind": restriction_count,
        "restriction_uturn": restriction_count,
    }
    values["total"] = sum(values.values())
    return values


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nodes", type=int, required=True)
    parser.add_argument("--edges", type=int, required=True)
    parser.add_argument("--restricted-nodes", type=int, required=True)
    parser.add_argument("--restrictions", type=int, required=True)
    args = parser.parse_args()
    print(json.dumps(estimate_bytes(args.nodes, args.edges, args.restricted_nodes, args.restrictions), indent=2))


if __name__ == "__main__":
    main()
