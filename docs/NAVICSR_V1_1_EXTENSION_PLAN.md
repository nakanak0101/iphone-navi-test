# NAVICSR v1.1 Extension Plan

Status: experiment only. No production PWA wiring.

## Goals
- Preserve the exact NAVICSR1 1.0 layout: 14 descriptors, 296-byte header, identical field meanings.
- Add minor version 1.1 sections after the original 14 sections.
- Preserve road name, highway class, layer, bridge/tunnel/toll and one-way data.
- Add a deterministic 0.005-degree spatial-cell index for directed edges.
- Keep schemaVersion 3 JSON.gz as production source of truth; CSR remains experimental/default-off.

## Proposed v1.1 sections (indices 14–23)
14 `way_name_offsets`: Uint32[wayCount + 1]
15 `way_name_utf8`: Uint8[variable bytes]
16 `way_highway_offsets`: Uint32[wayCount + 1]
17 `way_highway_utf8`: Uint8[variable bytes]
18 `way_layer`: Int16[wayCount]
19 `way_flags`: Uint16[wayCount] (bridge=1, tunnel=2, toll=4, oneway=8)
20 `edge_oneway`: Uint8[edgeCount]
21 `grid_cell_keys`: Uint64[gridCellCount]
22 `grid_offsets`: Uint32[gridCellCount + 1]
23 `grid_edge_indices`: Uint32[gridEdgeReferenceCount]

Variable section counts are derived from validated descriptor byte lengths. No v1.0 field or section is repurposed.

## Spatial index semantics
- Cell size: 0.005 degrees in longitude and latitude.
- Index each directed edge in every cell touched by its straight segment, not only its source node.
- Pack keys as (uint32(cellX) << 32) | uint32(cellY), sorted ascending.
- Each cell's edge indices are sorted and unique.
- Grid results are candidates only; nearest-segment distance must still be calculated exactly.
- This step does not add route geometry.

## Validation gates
1. Existing v1.0 fixture decodes unchanged.
2. v1.1 builder fixture round-trips Japanese UTF-8 names and all way/edge attributes.
3. Invalid string offsets, grid offsets and edge references fail closed.
4. 20-graph random equivalence and typed-grid route tests pass.
5. Build real Chiba CSR and compare routes with JSON v3; CSR remains off by default.
