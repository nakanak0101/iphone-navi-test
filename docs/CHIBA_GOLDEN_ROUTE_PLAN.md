# Chiba Golden Route Validation Plan

Status: test plan only. Fixed real OSM node-pair fixtures are not yet bound.

## Route classes
- Short urban route in Chiba city.
- Hanamigawa ↔ Chuo ward cross-area route.
- Toll-road / expressway access route.
- Bridge and tunnel routes.
- One-way-heavy city-centre route.
- Turn-restriction junction route.
- Toll-avoidance route.
- Shortest-distance versus fastest-time pair.
- Long cross-city route.

## Assertions
- Same endpoints and node IDs exist in JSON v3 and CSR.
- Compare reachability, distance, ETA, first/last node and edge count.
- Target <=3% distance/time deviation for comparable legal routes.
- Every traversal respects directed connectivity and one-way data.
- No prohibited via-node turn is traversed.
- Count unsupported via-way/conditional restrictions; do not claim strict completeness while any remain.
- Never retry a failed route without turn restrictions.

## Data binding
The repository does not yet have a checked-in stable set of 10 Chiba OD node IDs. Derive pairs from a hash-pinned graph artifact and commit the resulting fixture with graph provenance before calling it a golden route suite.
