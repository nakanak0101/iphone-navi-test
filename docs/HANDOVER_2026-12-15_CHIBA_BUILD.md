# iPhone NAVI — Detailed work and Chiba build handover (2026-12-15)

**Repository:** nakanak0101/iphone-navi-test  
**Main PR:** #16 — https://github.com/nakanak0101/iphone-navi-test/pull/16  
**Workflow:** Run 49524081061 — conclusion: success  
**PR head:** 853be0431ebc66bdfeac9735eeb0f849d112e06f  
**Embedded sourceCommit:** a82ea424db4c1af5bfaa77d07f732b00e1a1bcef

## 1. Chiba build completed

The workflow completed Chiba basemap/routing/POI/address build, standalone CSR experiment, complete offline package assembly, diagnostics, and uploads.

- Routing nodes: 1,944,936
- Directed edges: 4,173,198
- POIs: 90,715
- PMTiles built: true
- Build elapsed: 56:41.46
- Runner maximum RSS: 6,746,368 KiB (not an iPhone RAM estimate)
- Offline package ZIP CRC check: PASS; 1,115 entries

## 2. GitHub Actions artifacts

| Artifact | ID | Bytes | GitHub SHA-256 |
|---|---:|---:|---|
| Offline package | 16877001876 | 188,174,315 | cf49c3c3bcbb33021e3b1e0d7bb872f1e976e31197c6caa067ba32cea65b7c5c |
| CSR experiment | 16876072171 | 39,793,110 | 9ae2bf710be7697060a5511fe8581cdf6282ca48e268e253afc7c38ac0c3590e |
| Build diagnostics | 16875472761 | 3,674 | 77de967e12b9caed8df85a5f729388d625c12c98d568f2dd080e8053641eb83a |

Independently downloaded ZIP CRC checks passed. The detailed handover ZIP contains these exact original artifacts and supporting inventory/metadata/logs.

## 3. Main data sizes and SHA-256

| File | Bytes | SHA-256 |
|---|---:|---|
| chiba-routing.json.gz | 77,307,401 | fe31cd387a96838d54b2876e2f2aff3e1ba8af3a1e6e1006f4199c7f09db14e2 |
| chiba-poi.json.gz | 4,810,272 | e11cde81dfe240b47fd55ecf505a9fd0fa6ca159b600e4b16723ac8bd692478b |
| chiba-addresses.json.gz | 502,482 | 4e7888ca60eb2082cec45e1686a3f2bd78bfba6c1c001603a6b6a9e3935cf213 |
| chiba.pmtiles | 98,985,992 | bb2174e00b0c4e15cecd9b817e9003371b558b13c64a8a4f364e8a551cc6785c |

Gzip streams were verified using bounded 1 MiB reads: routing expands to 937,613,025 bytes; POI to 29,444,514 bytes; addresses to 2,866,748 bytes. PMTiles header is PMTiles v3; catalog stores 24 hashes at 4 MiB per chunk.

## 4. Routing limitations

All-source-PBF restriction relations: 6,940 found; 609 compiled; 4,524 outside graph; 1,018 unsupported semantics; 770 malformed; 19 filtered by profile. Via-way/conditional restrictions and some same-way restrictions are not compiled. Vehicle-specific dimensions/weight restrictions are not modeled. Complete accounting/warnings are retained in the JSON records and full handover ZIP.

## 5. CSR experiment

Standalone output: chiba-routing.csr 98,466,093 bytes and metadata JSON 2,741 bytes. CSR remains experimental, is not consumed by PWA runtime, and does not replace schemaVersion 3 JSON.gz. It omits road names, route geometry and GPS spatial index; via-way/conditional restrictions are not encoded.

## 6. Parallel work / CI

- PR #20: https://github.com/nakanak0101/iphone-navi-test/pull/20 — head 926c1d524241877bb0b55bfc94d599b1fce570d3. Fresh-process curl retry/resume and local HTTP interruption test passed in Run 49528417841. PR #16's completed build used the older wrapper; newer wrapper integration into PR #16 remains pending.
- PR #21: https://github.com/nakanak0101/iphone-navi-test/pull/21 — head 114999c54beb98c97b5bee560b2447c80697cbd1. Confirms PMTiles still buffers the full response Blob before bounded slice hashing; this is not end-to-end streaming.
- PR #22: https://github.com/nakanak0101/iphone-navi-test/pull/22 — head 580cb8f7057fb71f782e9db50ae2f5ccc02e4892. Run 49532691601 passed local resume, Range static server, PMTiles boundary, PowerShell structure, Safe Mode and documentation checks.
- All these PRs remain open Draft and unmerged.

## 7. Compatibility / boundaries

schemaVersion 3 JSON.gz remains default/authoritative. CSR/NAVICSR1 stays experimental and default-off; PWA does not use it. Safe Mode map-only recovery and privacy-safe stage diagnostics are included. No Pages/Firebase/production deployment, no merge.

## 8. Actual-device tests still pending

No Windows PowerShell tunnel test or physical iPhone Safari test is claimed. Still to test: HTTPS tunnel access, MapLibre rendering, PMTiles Range reads, offline display after reload/restart, address/POI search, GPS follow, route finding/long routes, forced-termination recovery, and WebKit process memory. performance.memory is JS heap telemetry, not total WebKit RAM.

## 9. Next actions

1. Integrate PR #20's tested resume wrapper into PR #16 before the next full build; preserve current artifact provenance.
2. Keep this ZIP immutable as the current data snapshot.
3. Design PMTiles Response.body streaming into a staging store with resumability, per-chunk integrity, atomic promotion and interruption tests.
4. Rebuild and reverify inventory, build-info, runtime JS hashes, PMTiles full/chunk hashes and schemaVersion 3 compatibility.
5. Proceed to actual Windows + iPhone Safari testing.
