# Two-pass streaming converter memory experiment

Status: design only. No production loader changes.

## Why a second pass
The current one-pass stream prototype retains fixed-size edge blocks for all 4,173,284 edges, then allocates the final CSR arrays and copies every block during finish(). This reduces parser string/object lifetime but still duplicates a substantial amount of edge storage at the peak.

For the current Run #169 candidate counts (1,945,027 nodes and 4,173,293 edges), one 262,144-edge block reserves fixed-width arrays totalling 27 bytes per edge. Sixteen blocks therefore reserve about 113.25 MB (108 MiB) before the final CSR arrays are allocated. The final edge arrays alone need about 91.54 MiB. This is a structural reason the one-pass peak is materially larger than its final typed-array size.

## Proposed two-pass flow
The same immutable saved Blob is streamed and gunzipped twice. No network body is reused; this mode requires a stable Blob source in IndexedDB or another replayable byte source.

### Pass 1 — index and size
- Parse node IDs and coordinates; build the node ID -> dense index lookup.
- Parse every edge in bounded batches, validate both endpoints and attributes, increment outDegree[from].
- Intern way IDs, names and highway strings in deterministic source order.
- Do not store edge records or edge objects after each batch.
- Parse the small turn-restriction array and record supported/skipped counters.
- Prefix-sum outDegree into the final CSR offsets.
- Allocate the final edge typed arrays once. Keep a fill cursor copied from the CSR offsets.

### Pass 2 — fill
- Re-open the exact same Blob and create a new blob.stream().pipeThrough(new DecompressionStream("gzip")).
- Scan the same schema-v3 document again. Validate node/edge/section counts.
- For each edge batch, look up dense endpoints and dictionary indexes, then write directly into the final CSR arrays at cursor[from]++.
- No intermediate edge blocks and no final copy.
- At completion, assert each cursor equals its corresponding next CSR offset, and all counts/Way dictionaries/restriction arrays match Pass 1.

## Approximate memory floor for the reported Run #138 data
These figures are allocation estimates from element counts, not Safari measurements:
- Node ID + longitude + latitude: about 29.7 MiB.
- CSR offsets: about 7.4 MiB.
- Final edge arrays (23 bytes per directed edge in this prototype): about 91.6 MiB.
- Open-address node hash at 2x capacity: about 16 MiB.
- Fill cursor: about 7.4 MiB.
- Restriction arrays, dictionaries, parser batches, decompressor buffers, WebKit/JS overhead and route-search workspace are additional.

The approximate structural floor before dictionary/runtime overhead is therefore about 152 MiB. This is lower than retaining all edge blocks and final arrays simultaneously, but must be measured. No iPhone RAM estimate is claimed.

## Trade-offs
- Two gzip decompressions and two JSON scans increase CPU time and energy.
- The source must be replayable and immutable. For iPhone NAVI, use the exact saved IndexedDB Blob twice; verify its byte count/hash/BUILD_ID before beginning.
- Do not stream twice from two separately fetched network responses unless both are pinned to the same verified source hash.
- If Safari is interrupted during either pass, do not mark the graph complete. Preserve the existing Safe Mode and saved JSON source.
- The final graph must not be exposed to route search until Pass 2 completes and all cursors, counts and checksums validate.

## Acceptance test
Compare one-pass and two-pass outputs against a NAVICSR1 binary built from the exact same schema-v3 JSON.gz. Require all 14 sections, node/edge/way counts and supported via-node restrictions to match exactly. Record total elapsed time, Pass 1/Pass 2 time, peak host RSS, final array byteLength and parser batch size. Then separately profile actual iPhone Safari using a saved Blob. The one-pass result remains a baseline until a two-pass implementation passes all gates.
