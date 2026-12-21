# iPhone Web Runtime Hardening — isolated acceptance gates

Date: 2026-12-21

Status: Draft-only parallel work based on the current V1.6.2 integration branch. No runtime patch, package change, merge, Pages deployment, or Firebase deployment is made by this PR.

## Verified starting point

- Source branch: `integrate/v1.6.2-source-20261205`
- Baseline archive: `iphone_navi_v1_6.zip`
- Archive SHA-1 (Git blob): `0b89fbfec0f8d3409186d85b3033c88afa263edd`
- Existing deterministic patch chain includes Japanese search, graph consume/memory, storage preflight, storage persistence, and Service Worker network-only region-data handling.
- Existing working tree explicitly treats the baseline archive plus patchers as the source of truth; the separate app-tree ZIP is not substituted.

## Confirmed WebKit simulation evidence (PR #57, Run #33)

- Playwright WebKit 27.2 on Linux, iPhone-like logical viewport 390×844, DPR 3; landscape 844×390.
- No horizontal overflow; document width 390 portrait and 844 landscape.
- Service Worker controlled the app shell; 1,065 cached requests.
- Offline reload after network disable restored the demo route (7.6 km).
- Synthetic geolocation yielded accuracy 8 m.
- Page errors: 0; console errors: 0; failed requests: 0.
- `navigator.maxTouchPoints=0`: actual touch hardware was not simulated.
- `navigator.storage.persist()` unavailable.
- Standalone Blob → IndexedDB capability probe failed; app-level IndexedDB Blob fault scenarios were therefore not run.
- `performance.memory` unavailable.
- The 77,317,862-byte routing gzip was streamed/size-checked on the host; the 937,708,008-byte expanded JSON was not parsed or loaded in WebKit.

These results are browser smoke-test evidence only, not proof of iOS Safari process-memory behavior or full graph load success.

## Implementation candidates to validate independently

1. POI/address first-use loading: defer their parse until explicit destination search, with region/generation guards, single-flight promise, retry after failure, and preserved result order.
2. Per-file download lifetime: release chunk references after Blob construction; limit Blob and digest buffer lifetimes to one file; retain exact SHA-256, size, PMTiles header, sequential writes, and manifest commit semantics.
3. Runtime compatibility: keep schemaVersion 3 JSON.gz and existing IndexedDB store/key/manifest contracts unchanged.
4. Graph conversion: retain consume path as opt-in; it runs after JSON.parse and therefore cannot be claimed to reduce JSON parse peak.

PR #53 contains candidate patchers and Node fault-injection tests; it must remain separately reviewed before transplanting any change. This PR records the cross-cutting acceptance gates so the web runtime work does not mistake a patcher fixture for browser/device validation.

## Required next checks

- Apply candidate patchers to the exact archive SHA above, then apply the full existing V1.6.2 patch chain twice and require byte-identical second pass.
- Run existing Japanese destination/address search regressions for `千葉駅`, `幕張メッセ`, `らーめん`, and `260-0026`, including ordered-result comparisons before/after lazy load.
- Exercise missing POI with valid addresses, missing addresses, corrupt payload, retry after IndexedDB read error, two simultaneous searches, and rapid region switch while a load is pending.
- Exercise download failure at each stage: fetch, byte count, SHA-256, PMTiles header, asset transaction, and manifest commit. The old manifest and previous generation must remain active on every failed update.
- Verify Service Worker never stores region/catalog data in Cache Storage and still restores static shell offline.
- On WebKit, add real Blob IndexedDB round-trip probe; if the environment blocks it, mark all dependent scenarios BLOCKED (never PASS).
- Test actual full graph expansion/parse separately under a bounded worker/process with explicit peak-memory and termination reporting; do not load 937 MB expanded text in the standard UI smoke run.
- Native iOS Safari test remains required for real touch, GPS permission, background/foreground, IndexedDB Blob semantics, memory ceiling/jetsam, map activation, route calculation, and offline relaunch.

## Non-negotiable boundaries

- Do not change road inclusion/access/speed/one-way/turn policy as a side effect of frontend memory work.
- Do not promote CSR/NAVICSR1 to default.
- Do not alter schemaVersion 3 compatibility or canonical JSON.gz authority.
- No broad POI tag removal until the consumer audit and full-region rebuild prove compatibility.
- Keep all PRs Draft/Open/unmerged. No Pages or Firebase deployment.
