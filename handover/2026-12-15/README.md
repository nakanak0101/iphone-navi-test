# iPhone NAVI handover snapshot — 2026-12-15

Detailed project handover and verification summary: [iphone_navi_handover.md](./iphone_navi_handover.md)

Startup crash-recovery design (proposal only): [SAFEMODE_SPEC.md](./SAFEMODE_SPEC.md)

PMTiles chunk verification design (proposal only): [PMTILES_CHUNK_VERIFICATION_DESIGN.md](../../docs/PMTILES_CHUNK_VERIFICATION_DESIGN.md)

OSM restriction accounting contract (proposal only): [OSM_TURN_RESTRICTION_ACCOUNTING.md](../../docs/OSM_TURN_RESTRICTION_ACCOUNTING.md)

Safe Mode synthetic state-machine contract test (not production integration): [graph-boot-safemode-contract.test.js](../../tests/graph-boot-safemode-contract.test.js)

Spatial lookup source audit and production-function benchmark: [SPATIAL_LOOKUP_PERFORMANCE_AUDIT.md](../../docs/SPATIAL_LOOKUP_PERFORMANCE_AUDIT.md)

Safe Mode patcher test against the actual V1.6.1 archive: [test_safe_mode_patcher.py](../../tests/test_safe_mode_patcher.py)

Production spatial lookup benchmark: [production-spatial-lookup.test.js](../../tests/production-spatial-lookup.test.js)

This snapshot records PR/CI state, Chiba offline artifacts, PMTiles local protocol test boundaries, memory risk, routing restriction gaps, navigation orientation/track status, invariants, and next steps.

Important: this is a dated snapshot, not a claim of real-device validation. Preserve schemaVersion 3 JSON.gz compatibility. Keep CSR experimental. Keep PR #2/#6/#7/#8/#9/#10/#11 Draft and do not merge/deploy without explicit authorization.
