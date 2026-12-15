# iPhone NAVI handover snapshot — 2026-12-15

Detailed project handover and verification summary: [iphone_navi_handover.md](./iphone_navi_handover.md)

Startup crash-recovery design (isolated patcher tested; not deployed): [SAFEMODE_SPEC.md](./SAFEMODE_SPEC.md)

PMTiles chunk verification (bounded client verifier tested; full download resume not implemented): [PMTILES_CHUNK_VERIFICATION_DESIGN.md](../../docs/PMTILES_CHUNK_VERIFICATION_DESIGN.md)

OSM restriction accounting (synthetic fixtures pass; same-PBF Chiba recount pending): [OSM_TURN_RESTRICTION_ACCOUNTING.md](../../docs/OSM_TURN_RESTRICTION_ACCOUNTING.md)

Safe Mode synthetic state-machine contract test (not production integration): [graph-boot-safemode-contract.test.js](../../tests/graph-boot-safemode-contract.test.js)

Spatial lookup source audit and production-function benchmark: [SPATIAL_LOOKUP_PERFORMANCE_AUDIT.md](../../docs/SPATIAL_LOOKUP_PERFORMANCE_AUDIT.md)

Safe Mode patcher test against the actual V1.6.1 archive: [test_safe_mode_patcher.py](../../tests/test_safe_mode_patcher.py)

Production spatial lookup benchmark: [production-spatial-lookup.test.js](../../tests/production-spatial-lookup.test.js)


PMTiles patcher regression against the actual V1.6.1 archive: [test_pmtiles_chunk_verification_patch.py](../../tests/test_pmtiles_chunk_verification_patch.py)

PMTiles verifier runtime tests: [pmtiles-chunk-verification.test.js](../../tests/pmtiles-chunk-verification.test.js)

OSM accounting patcher and fixture tests: [test_restriction_accounting_patch.py](../../tests/test_restriction_accounting_patch.py)

This snapshot records PR/CI state, Chiba offline artifacts, PMTiles local protocol test boundaries, memory risk, routing restriction gaps, navigation orientation/track status, invariants, and next steps.

Important: this is a dated snapshot, not a claim of real-device validation. Preserve schemaVersion 3 JSON.gz compatibility. Keep CSR experimental. Keep PR #2/#6/#7/#8/#9/#10/#11 Draft and do not merge/deploy without explicit authorization.
