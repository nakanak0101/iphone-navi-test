#!/usr/bin/env python3
"""Estimate fixed-width CSR arrays for a known graph size (not runtime heap)."""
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
    extra_resident_bytes: int = 0,
) -> dict:
    """Estimate CSR fixed arrays and selectable peak-workspace components.

    The routing workspace uses Float64 g-scores + Int32 parents per directed
    edge state plus one start state. A binary heap entry is conservatively
    modeled as an Int32 state and Float64 priority (12 bytes); actual JS object
    heaps may use substantially more. Input-copy and other resident memory are
    explicit optional scenarios, not silently included in the fixed total.
    """
    counts = (node_count, edge_count, restricted_node_count, restriction_count)
    if any(not isinstance(value, int) or value < 0 for value in counts):
        raise ValueError("graph counts must be non-negative integers")
    if restricted_node_count > node_count or restricted_node_count > restriction_count:
        raise ValueError("restricted-node counts are inconsistent")
    if heap_entry_capacity is not None and (
        not isinstance(heap_entry_capacity, int) or heap_entry_capacity < 0
    ):
        raise ValueError("heap_entry_capacity must be a non-negative integer")
    if input_copy_bytes < 0 or extra_resident_bytes < 0:
        raise ValueError("additional byte estimates must be non-negative")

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
    values["fixed_array_total"] = sum(values.values())
    state_count = edge_count + 1
    values["dijkstra_gscore"] = state_count * 8
    values["dijkstra_parent"] = state_count * 4
    values["dijkstra_workspace_without_heap"] = (
        values["dijkstra_gscore"] + values["dijkstra_parent"]
    )
    values["heap_entry_capacity"] = heap_entry_capacity
    values["heap_entry_bytes_estimate"] = (
        heap_entry_capacity * 12 if heap_entry_capacity is not None else None
    )
    values["search_workspace_estimate"] = (
        values["dijkstra_workspace_without_heap"] + values["heap_entry_bytes_estimate"]
        if values["heap_entry_bytes_estimate"] is not None else None
    )
    values["input_copy_bytes"] = input_copy_bytes
    values["extra_resident_bytes"] = extra_resident_bytes
    values["peak_scenario_estimate"] = (
        values["fixed_array_total"] + values["dijkstra_workspace_without_heap"]
        + (values["heap_entry_bytes_estimate"] or 0)
        + input_copy_bytes + extra_resident_bytes
    )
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
