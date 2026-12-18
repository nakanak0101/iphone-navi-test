# Candidate: exclude highway=planned from motorcar routing

Updated: 2026-12-19 JST

## Evidence

Run #158 (50313478924) is a fresh-source build from kanto-261217.osm.pbf dated 2026-12-17. The bounded candidate audit sampled four regional highway=planned ways and all four were present in the emitted schemaVersion 3 routing graph:

| OSM way ID | emitted directed edges | emitted speed |
|---|---:|---:|
| 1244084889 | 6 | 25 km/h |
| 1338546031 | 2 | 25 km/h |
| 1349712726 | 22 | 25 km/h |
| 363061172 | 22 | 25 km/h |
| **total** | **52** | **25 km/h** |

The exact Run #158 source-audit bundle was checked against its SHA256 manifest. tools/routing_rules.py SHA-256 is 57734b58c76d7df298655c2333be269c294efcc7a1af4bf06e0db5de7ccfead4. In that file, EXCLUDED contains proposed but not planned; compile_way_segments() then treats planned like any other unexcluded highway. SPEED has no planned entry, so speed_kmh() uses the 25 km/h fallback.

OpenStreetMap Wiki currently redirects highway=planned to highway=proposed and describes it as a route planned for construction before construction has begun: https://wiki.openstreetmap.org/wiki/Tag:highway%3Dplanned.

## Isolated candidate change

The patcher tools/apply_planned_highway_exclusion_candidate.py adds only the literal planned to the existing EXCLUDED set. It fails closed if the source anchor is absent/ambiguous or if the current exclusion set no longer matches the pinned Run #158 baseline.

The test fixture contains the exact relevant routing-rule functions extracted from the Run #158 source file and records the full source SHA-256 for provenance. Tests assert:

- Before the candidate patch, the fixture compiles a synthetic planned way into four directed edge records at 25 km/h.
- After the candidate patch, that planned way is rejected before creating nodes or edges.
- Existing proposed exclusion remains.
- service and residential ways still compile with their existing speed defaults.
- SPEED, ALLOWED and DENIED tables remain unchanged.
- The patch is idempotent and fails closed on unknown/ambiguous source.

## Important limits

- This PR is an isolated candidate only. The patcher is not wired into the Chiba builder workflow or application package.
- CI runs the pinned synthetic excerpt test only. It does not build a Chiba PBF, regenerate routing JSON.gz, or run route comparisons.
- The 52 observed edges are not yet proven to have been selected by any route.
- Before any integration, run all 90 directed IC/JCT OD checks and 181 rural POI reachability checks against before/after graphs; record any changed path or lost destination and preserve direction/turn checks.
- This candidate must not be combined with changes to track, service, services, rest_area, speed tables, access-purpose semantics, CSR, or production runtime.
- schemaVersion 3 JSON.gz remains authoritative. CSR/NAVICSR1 stays experimental/default-off.

Draft only. Do not merge or deploy.
