# iPhone NAVI real-device crash investigation and HTTPS preview plan

Date: 2026-12-20
Status: investigation plan; no production runtime or deployment changes in this document.

## Incident record

Observed on iPhone Safari through the private GitHub Codespaces forwarded HTTPS origin while using the Run #165 package:
- The regional download screen progressed to approximately 12.3 MB reported storage usage and displayed:
  `FetchEvent.respondWith received an error: Load failed`.
- A later retry appeared to proceed, after which Safari displayed its repeated-page-failure screen and repeatedly returned to the app before failing again.
- The app settings screen before the attempt reported 0 B and no regional data saved.
- These observations do not identify whether the 12.3 MB were committed, staged, or shell/cache usage. The exact failed URL, network response, JS heap, WebContent memory and iOS termination reason were not captured.
- Treat the event as a reproducible device-level stability incident, not proof of a particular memory limit or root cause.

## Baselines and known candidate changes

Keep the pinned `iphone_navi_v1_6.zip` V1.6.1 baseline and schemaVersion 3 JSON.gz authoritative.
Existing independent Draft work:
- Graph conversion consuming path: `tools/apply_graph_memory_patch.py`; opt-in `toGraph(raw,{consume:true})`, release raw node/edge references during conversion, replace temporary spatial-cell arrays/Set for short segments, compute speed without Object.values. Tests exist in `tests/test_graph_memory_patch.py` and `tests/graph-memory-consume.test.js`. CI host benchmark covers 100k-scale graph only; not iPhone memory evidence.
- Storage preflight: `tools/apply_storage_preflight_patch.py`; estimate quota/usage before download, block only when known free storage is insufficient, display unknown-estimate warning. Tests exist.
- Persistence status: `tools/apply_storage_persistence_patch.py`; request/query persistent storage when initiating download and expose persistence status. Tests exist; browser grant/durability remain best-effort.
- Service Worker cache isolation: `tools/apply_service_worker_cache_patch.py`; regional data/catalog requests bypass Cache Storage and use network no-store; previous cached regional copies are purged while app shell remains cached. Tests exist.
- POI tags slimming candidate in Draft PR #48: Run #158 exact POI transform 90,734 records, gzip 4,811,538 -> 2,732,333 bytes (-43.21%); expanded 29,449,657 -> 13,419,454 (-54.43%); four ordered search queries equivalent. Node/Linux post-GC heap and RSS reductions are host values only; full Chiba PBF rebuild and iPhone result remain outstanding.
- PR #45 has Safari measurement methodology docs; device metrics must remain Unmeasured until captured.

Do not duplicate these patchers blindly. First replay exact pinned-source patch chain on clean worktree, assert each patch idempotent, and inspect combined source interactions.

## Investigation hypotheses (not conclusions)

1. Service Worker fetch lifecycle / forwarded proxy behavior causes failed or aborted requests.
2. Large response bodies are buffered/decompressed or cloned more than once.
3. Routing gzip decode + JSON.parse + object graph conversion creates a high peak even if retained memory later falls.
4. Concurrent fetches, graph conversion and regional asset writes overlap, causing aggregate peak.
5. IndexedDB transactions / PMTiles persistence, quota eviction or a browser restart produces the visible failure.
6. Cache Storage duplicates region assets or stale shell clients hit an incompatible worker.
7. Safari/WebKit process termination occurs without a catchable JS exception; distinguish this from ordinary request failure and app-level errors.

## Required instrumentation before changing behavior

Record per phase, without storing user coordinates or route data:
- build SHA, GitHub Actions run ID/attempt, package manifest checksum, artifact SHA-256 and service-worker cache version.
- per-file request start/end, URL path (no query/token), status, content-length if present, transferred bytes, abort/error name/message and retry count.
- phases: manifest fetch, storage preflight, each asset fetch, Blob staging, checksum validation, IndexedDB transaction commit, read-back verification, graph gzip decode, JSON parse, graph conversion, POI/address activation, MapLibre/PMTiles init.
- performance.now durations, navigator.storage.estimate before/after, IndexedDB record counts/byte totals, app memory metrics only where API provides them.
- visibility/pagehide/pageshow/reload markers in session-scoped diagnostics. Never claim performance.memory is Safari process RAM.
- never rely solely on a final JS log to diagnose OS/WebKit kill; correlate with Mac Safari Web Inspector and, where available, device logs.

## Simulation matrix (desktop/CI first)

A. Network:
- fail first request, mid-body disconnect, HTTP 404/500, timeout, slow chunked transfer, offline transition, retry after reconnect.
- Service Worker installed/updated/stale client; old cache cleanup; no duplicate region payload in Cache Storage.
B. Integrity/storage:
- wrong manifest checksum, corrupt gzip, truncated Blob, missing required asset, quota unavailable, known insufficient quota, IndexedDB quota error, transaction abort at each asset boundary, read-back mismatch.
- assert failed attempt never marks region installed; previous active region and manifest remain readable; staging namespace is cleaned or safely resumable.
C. Concurrency:
- double-tap download, two same-region attempts, navigation away/pagehide while fetch running, app reload during write, rapid route/search request during lazy POI load.
- single-flight lock and explicit cancellation semantics.
D. Memory:
- compare baseline and candidate stages separately: download only; compressed staging; decompression; JSON.parse; graph conversion; route search; POI/address first-use.
- run fresh process repetitions and capture peak RSS/heap separately from post-GC retained heap. Node values are regression signals only, not iPhone thresholds.
E. Semantics:
- existing JS tests, address search regression, 90 directed IC/JCT OD and 181 rural POI canonical fixtures when present, one-way/turn restrictions, GPS map matching, spatial-index equivalence.
- keep track/service/services/rest_area; do not change road eligibility in this work.

## Runtime architecture experiments, one at a time

1. Confirm data-manager currently stages each resource and whether response body is cloned/buffered; no assumptions.
2. Eliminate redundant response cloning and byte copies only where fetch/Blob/IDB semantics allow and tests prove it.
3. Bound concurrency; serialize or tightly cap large assets if current code overlaps them.
4. Use Blob streaming / chunking only if it can preserve integrity checks and atomic install without creating worse per-chunk IDB overhead. Do not assume a streamed fetch bounds decoded JSON memory.
5. Keep routing JSON gzip as canonical format; measure decompression and parse separately. Consider chunked/tokenized parser only as a separate experiment with exact record equivalence.
6. Apply consumeGraphInput only after staging decode, at the conversion point; prove caller does not reuse raw input, and verify exception cleanup / restriction metadata.
7. Lazy-load POI and addresses on explicit first use using a single-flight Promise; keep map/routing boot independent, preserve ordered search behavior and retry on transient failure.
8. Treat POI slimming as separate candidate until full Chiba build and consumer audit pass.

## HTTPS private preview requirements

The existing PR #50 is not a clean isolated preview diff (it contains 57 changed files / 7,773 additions). Do not extend it as the preview's foundation.
Create a clean branch from `integrate/v1.6.2-source-20261205` (this branch is only the patched build pipeline, and still needs clean comparison to main).
The preview build must:
- be a PR-only / workflow_dispatch validation path; never invoke Pages configure/upload/deploy steps.
- never change Pages settings or public visibility.
- build from explicit target ref/commit; record exact app commit SHA and source ZIP SHA256.
- upload a short-lived package artifact with a run-specific identifier.
- generate SHA256SUMS and artifact metadata JSON; compare manifest and files on download.
- deploy via Codespaces forwarded port with visibility private only; never instruct setting public.
- provide shell script that uses preinstalled Python in Codespaces devcontainer image or installs dependencies during image creation (not ad hoc missing runtime).
- avoid hardcoded Run #165. Require explicit RUN_ID or discover a successful run for an explicit SHA, then verify workflow name, branch, commit SHA, artifact name and expiration.
- avoid untrusted PR code execution in a privileged token context; use read-only checkout/download credentials and least permissions.
- clearly state preview is a private development origin; IndexedDB, Cache Storage and service worker are origin-scoped, so it does not reproduce the Pages production origin's existing data/cache. Add a resettable test profile/unique path only where the app's base-path rules allow; do not silently clear storage.
- show SHA in the app diagnostic panel or footer and export a small build-info.json, not in user-visible production UI.

## Acceptance gates

1. Existing test suites and patcher idempotency pass.
2. Run from a single immutable artifact; package/manifest/checksum verification passes.
3. Simulation suite proves retries, transaction rollback, and no incomplete install.
4. Host benchmark reports phase timings, peak RSS, post-GC heap separately; no iPhone limits inferred.
5. Actual iPhone run at the private HTTPS origin: cold launch, regional download, restart, offline launch, route search, map match; screen recording plus Web Inspector timeline and network evidence if available.
6. At least three clean repetitions without Safari page crash to claim a preliminary pass; this is not proof for all devices.
7. Record device model / iOS / Safari / launch mode / available free storage and exact build SHA.
8. Keep Draft/Open, no merge, no Pages/deploy, no CSR default change, no schema migration.

## Stop conditions

- Any mismatch in search result IDs, route semantics, restrictions or data manifest.
- Any partially-installed region after injected failure.
- Any candidate increases peak host memory materially without clear tradeoff.
- Artifact SHA mismatch, build SHA mismatch, wrong PR/ref, expired or ambiguous artifact.
- Any need to make the Codespaces port public or modify production Pages.
