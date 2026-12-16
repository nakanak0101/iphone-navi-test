# Chiba Golden Route Validation Plan

Status: test plan only. Real OSM node-pair fixtures have not yet been bound.

## Required route classes
- Urban short route within Chiba city
- Route crossing Hanamigawa and Chuo wards
- Expressway-access route with toll roads
- Bridge and tunnel routes
- One-way-heavy city-centre route
- Turn-restriction junction route
- Toll-avoidance route
- Shortest-distance versus fastest-time comparison
- Long cross-city route

## Assertions
- Same endpoints and node IDs exist in both JSON v3 and CSR.
- Compare reachability, total distance, ETA, first/last node and edge count.
- Target <=3% relative distance/time deviation for comparable legal routes.
- Every traversal respects one-way data.
- No prohibited via-node turn is traversed.
- Unsupported via-way or conditional restrictions are counted; strict completeness cannot be claimed while any remain.
- Never retry a route without turn restrictions.

## Data binding still needed
The generated Chiba package does not currently expose a checked-in stable set of 10 OD node-ID pairs. Derive and record the pairs from a hash-pinned graph artifact, and commit the fixture with graph provenance before calling this a golden route suite.
