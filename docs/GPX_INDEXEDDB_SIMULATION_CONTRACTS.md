# GPX 1.1 and IndexedDB validation contracts

Status: implementation-independent contract tests and design. Does not claim application integration.

## 1. GPX 1.1 export rules

- Export one track (<trk>) per recorded activity.
- Export one <trkseg> for each continuous GPS segment. Never merge adjacent segments.
- Export <trkpt lat="..." lon="..."> with UTC ISO-8601 <time>.
- Export <ele> only when altitude is finite and explicitly available.
- Track/segment names and notes must be XML escaped.
- Decimal values must be finite, within coordinate range, and use locale-independent decimal points.
- Export order must be stable by segment then point sequence.
- Empty segments are omitted; an activity with no valid points is rejected or clearly represented as empty, never fabricated.
- The XML declaration and GPX 1.1 namespace must be present.

## 2. GPX 1.1 import rules

- Accept GPX 1.1 namespace-aware documents. If GPX 1.0 compatibility is later needed, add explicit fixtures.
- Validate latitude/longitude as finite values within [-90,90] and [-180,180].
- Validate timestamps as parseable timezone-aware values; normalize to UTC epoch milliseconds.
- Preserve each <trkseg> boundary and point ordering.
- Reject duplicate/out-of-order timestamps within a segment unless a documented normalization strategy is chosen.
- Reject malformed XML and documents beyond a configurable byte/point limit.
- Never resolve external entities or external DTD references. Reject DOCTYPE declarations.
- Ignore unsupported extension data only when doing so cannot alter core point/time/segment semantics; report skipped metadata to the user.
- Do not accept <rte> or <wpt> as a recorded track unless an explicit import mapping is provided.

## 3. Round-trip invariants

For an export -> import -> export cycle:
- Track segment count remains unchanged.
- Per-segment point counts remain unchanged.
- Latitude and longitude remain equal within an explicit decimal-format tolerance.
- UTC timestamps remain equal to millisecond precision when the original timestamp had millisecond precision.
- Altitude presence/value remains unchanged when finite.
- Names and notes survive XML escaping and decoding.
- Separate segments remain disconnected.

## 4. IndexedDB schema proposal

Database: `iphone-navi-tracks`

Version 1 stores:
- `tracks`: keyPath `trackId`; fields include schemaVersion, name, createdAtMs, startedAtMs, endedAtMs, state, pointCount, distanceM, lastSegmentId.
- `trackPoints`: compound keyPath [`trackId`, `segmentId`, `sequence`]; indexes trackId and [trackId, timestampMs].
- `settings`: key/value; orientation preference is separate from track data and defaults to current legacy behavior until a deliberate product choice.

Transactions:
- Append a batch and update track metadata in the same readwrite transaction.
- Update pointCount and end time only after the same transaction commits.
- Do not store a precomputed distance that includes a gap between segments.
- Use bounded batches to limit transaction duration and memory.
- Serialize writes per track so sequence IDs cannot duplicate.

Failure handling:
- IndexedDB unavailable: show unsupported state before recording begins.
- QuotaExceededError / AbortError: stop accepting new points, preserve all committed points, surface explicit recoverable state, do not delete prior tracks.
- Version change / blocked upgrade: explain reload/close-other-tabs recovery; never silently overwrite.
- Corrupt record: skip it only with a surfaced export/repair diagnostic; do not silently claim complete recovery.

## 5. Browser-independent test harness requirements

GPX tests should not depend on browser DOMParser. Use a known XML parser dependency already present in the source archive if available, otherwise select a minimal parser only after dependency and bundle-size review.

IndexedDB tests should use an isolated fake implementation only for deterministic logic checks, and separate actual Safari checks for transaction semantics, quota, persistence and eviction.

## 6. Remaining real-device checks

- Offline GPX export from saved track.
- GPX import without network access.
- iOS file picker/share sheet behavior.
- IndexedDB survives reload and app relaunch.
- Interrupted transactions recover without corrupting committed data.
- Storage pressure and explicit website-data deletion are explained correctly.
- Battery and write frequency under long drive/walk sessions.

No automatic upload of track files or point coordinates. No Pages deployment or merge.

## 7. Known scope of the fixture parser
The current CI GPX fixture uses the Python standard-library XML parser in an isolated test harness and rejects DOCTYPE/entity declarations before parsing. It does not provide browser-side production parsing, does not implement GPX extension preservation, and is not a substitute for a reviewed namespace-aware parser integrated into the PWA. Production implementation must use a supported XML parser, test namespace prefixes, alternate valid attribute ordering, whitespace, multiple tracks, malformed entities, and payload limits.
