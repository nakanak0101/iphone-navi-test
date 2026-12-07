#!/usr/bin/env python3
"""Estimate CSR resident arrays and routing workspace separately.

This is arithmetic only. It is not a JavaScript heap or iOS WebKit measurement.
"""
from __future__ import annotations

import argparse
import json


def estimate_bytes(
    node_count: int,
    edge_count: int,
    restricted_node_count: int,
    restriction_count: int,
    *,
    heap_entry_capacity: int | None = None,
    input_copy_bytes: int = 0,
    other_resident_bytes: int = 0,
) -> dict:
    counts = (node_count, edge_count, restricted_node_count, restriction_count)
    if any(not isinstance(value, int) or value < 0 for value in counts):
        raise ValueError("graph counts must be non-negative integers")
    if restricted_node_count > node_count or restricted_node_count > restriction_count:
        raise ValueError("restricted-node counts are inconsistent")
    if heap_entry_capacity is not None and (
        not isinstance(heap_entry_capacity, int) or heap_entry_capacity < 0
    ):
        raise ValueError("heap_entry_capacity must be a non-negative integer")
    if input_copy_bytes < 0 or other_resident_bytes < 0:
        raise ValueError("additional byte estimates must be non-negative")

    arrays = {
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
    arrays["fixed_array_total"] = sum(arrays.values())

    state_count = edge_count + 1
    workspace = {
        "dijkstra_gscore": state_count * 8,
        "dijkstra_parent": state_count * 4,
        "heap_entry_capacity": heap_entry_capacity,
        # The current typed heap stores Uint32 state + Float64 priority.
        "heap_entry_bytes_estimate": (
            heap_entry_capacity * 12 if heap_entry_capacity is not None else None
        ),
    }
    workspace["workspace_without_heap"] = (
        workspace["dijkstra_gscore"] + workspace["dijkstra_parent"]
    )
    workspace["workspace_with_heap_estimate"] = (
        workspace["workspace_without_heap"] + workspace["heap_entry_bytes_estimate"]
        if workspace["heap_entry_bytes_estimate"] is not None else None
    )

    scenario = {
        "input_copy_bytes": input_copy_bytes,
        "other_resident_bytes": other_resident_bytes,
    }
    scenario["peak_scenario_without_heap"] = (
        arrays["fixed_array_total"] + workspace["workspace_without_heap"]
        + input_copy_bytes + other_resident_bytes
    )
    scenario["peak_scenario_with_heap_estimate"] = (
        scenario["peak_scenario_without_heap"] + (workspace["heap_entry_bytes_estimate"] or 0)
    )

    return {"graph_arrays": arrays, "route_workspace": workspace, "scenario": scenario}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nodes", type=int, required=True)
    parser.add_argument("--edges", type=int, required=True)
    parser.add_argument("--restricted-nodes", type=int, required=True)
    parser.add_argument("--restrictions", type=int, required=True)
    parser.add_argument("--heap-entry-capacity", type=int)
    parser.add_argument("--input-copy-bytes", type=int, default=0)
    parser.add_argument("--other-resident-bytes", type=int, default=0)
    args = parser.parse_args()
    print(json.dumps(estimate_bytes(
        args.nodes, args.edges, args.restricted_nodes, args.restrictions,
        heap_entry_capacity=args.heap_entry_capacity,
        input_copy_bytes=args.input_copy_bytes,
        other_resident_bytes=args.other_resident_bytes,
    ), indent=2))


if __name__ == "__main__":
    main()
