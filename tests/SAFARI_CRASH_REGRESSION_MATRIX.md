# iPhone NAVI Safari crash / memory regression test matrix

Date: 2026-12-20
Scope: synthetic and fixture-based regression tests only. This does not replace iPhone/WebKit measurement.

## Phase model

Treat download/persistence and runtime activation as separate lifecycles:
1. fetch manifest + validate allowed region/asset list
2. preflight quota estimate (advisory when unavailable; never treat quota as guaranteed)
3. bounded fetch of each asset
4. stream/Blob staging without unnecessary response clones
5. verify size/hash before an asset becomes eligible
6. IndexedDB staging transaction
7. read-back verification
8. atomic active-manifest switch
9. later app startup: decode routing gzip
10. parse schemaVersion 3 JSON
11. convert graph, with consuming path only after ownership confirmed
12. independently load POI/address when needed
13. MapLibre/PMTiles initialization

Each phase must emit start/end/error diagnostic records including elapsed duration, asset key, byte count and error category. Avoid query strings, coordinates, tokens and personal destination data.

## Failure injection cases

| Case | Injected failure | Expected result |
|---|---|---|
| F01 | manifest HTTP 404 | no staging DB writes; show clear error |
| F02 | asset HTTP 500 before body | no active manifest switch; retry possible |
| F03 | disconnect after partial body | incomplete asset rejected; no active manifest switch |
| F04 | checksum mismatch after full transfer | bad staged asset discarded; existing region unchanged |
| F05 | gzip corrupt/truncated | reject activation; do not mark installed |
| F06 | IndexedDB transaction abort | whole transaction rolls back; prior manifest remains |
| F07 | QuotaExceededError mid-write | rollback; show storage-specific message; do not auto-delete user data |
| F08 | browser reload during staging | recover/cleanup staging; installed region remains valid |
| F09 | two download taps | single-flight same region; only one writer |
| F10 | cancel/navigation/pagehide | request cancellation is deterministic; no orphan active state |
| F11 | response body clone path | assert no second full-size body clone; use one consumer |
| F12 | missing asset after staging | read-back verification fails; rollback active switch |
| F13 | stale service worker | shell update path succeeds; region assets never copied into Cache Storage |
| F14 | origin restart / Codespaces recycle | app explains storage scope; no assumption of production-origin persistence |

## Assertions after every failed import/download

- region manifest currently active is byte-for-byte unchanged
- previously installed asset handles still resolve
- no staged asset is reachable through active region lookup
- retries do not duplicate records/chunks
- reported stored byte totals reflect committed assets, not received bytes
- failed attempt status is not "installed"
- errors do not force an app reload loop

## Memory instrumentation contract

Host-side harness reports separately:
- gzip compressed bytes
- decompressed stream bytes
- JS string/JSON parse duration
- graph conversion duration
- peak RSS (process maximum if supported)
- heap before parse, after parse, after graph conversion, after GC
- retained heap and RSS are distinct fields

Run baseline/candidate in separate fresh processes with identical artifact checksum and runtime version. Include warm cache and cold cache as separate cases. Use 1x, 2x and failure-at-half-body fixtures to study scaling; synthetic scaling is not a device limit.

Do not define pass/fail using unsupported universal Safari RAM numbers. Only a measured device-specific regression budget can become a future gate.

## Graph conversion contract

- Default `toGraph(raw)` must remain non-destructive.
- `toGraph(raw,{consume:true})` may only be called by a caller that relinquishes ownership of raw.
- preserve schemaVersion 3 metadata and all supported turn restrictions.
- exception during conversion must not leave shared state falsely marked installed.
- nearestSegments short/long segment equivalence; one-way, no/only-turn restrictions and route path remain equivalent.
- test both success and exceptions after node release and during edge iteration.

## Lazy POI/address contract (separate candidate)

- one in-flight load Promise per region/key
- search awaits load, startup/map initialization does not
- if fetch/parse fails, Promise resets so a later search can retry
- repeat searches reuse loaded array/index
- concurrent calls share one result and do not parse twice
- preserve exact result order/IDs for representative queries
- cold offline restore loads from IndexedDB without network
- no new POI/address blob is added to routing graph or map shell memory before needed

## Acceptance report format

For each run attach:
- source commit SHA and source archive SHA256
- GitHub Actions run ID + attempt
- test case ID and injected failure point
- expected vs actual outcome
- asset bytes received / bytes committed
- transaction rollback evidence
- host memory metrics with runtime/OS and units
- iPhone model/iOS/build SHA and Web Inspector capture when available
- explicit "not measured" for any unavailable iPhone process metric
