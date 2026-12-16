# NAVICSR v1.1 Extension Plan

Status: design + compatibility guard only. No production PWA wiring.

## Goals
- Preserve the exact NAVICSR1 1.0 layout: 14 descriptors, 296-byte header, same field meanings.
- Add minor version 1.1, extending the section table after the original 14 sections.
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

The table length and variable section element counts are derived from exact descriptor byte lengths after checking alignment and divisibility. No existing v1.0 header fields or sections are repurposed.

## Spatial index semantics
- Cell size is 0.005 degrees in longitude and latitude.
- Each directed edge is indexed in every cell traversed by its straight segment, not merely the source-node cell.
- Keys pack (uint32(cellX) << 32) | uint32(cellY) and are sorted ascending.
- Each cell's edge indices are sorted and unique.
- The grid is a candidate accelerator only. Final distance-to-segment checks remain mandatory.
- Route geometry is not added in this step.

## Validation required before runtime release
1. Existing v1.0 fixture still decodes using the new runtime.
2. v1.1 builder fixture round-trips Japanese UTF-8 road names, highway, layer, bridge/tunnel/toll and oneway.
3. Malformed offset/string-table/grid descriptors fail closed.
4. Every edge index is in range; keys strictly sorted; offsets monotonic and complete.
5. Run the 20-random-graph equivalence suite and typed-grid suite.
6. Build real Chiba CSR and compare CSR-vs-JSON routes. Never switch default on.
