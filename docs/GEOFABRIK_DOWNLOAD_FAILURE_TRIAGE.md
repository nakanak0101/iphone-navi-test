# Geofabrik download failure triage

The integrated Chiba build uses a Geofabrik Kanto PBF download. A previous run (49499225437) failed before parsing any OSM data:

```
curl: (7) Failed to connect to download.geofabrik.de port 443
Process completed with exit code 7
```

Runner diagnostics showed about 64 MiB maximum RSS and ample disk and memory. This is an external TCP/TLS reachability failure, not an OSM parser or iPhone memory failure.

## Retry policy

- Retry transient DNS, connection reset, timeout, HTTP 429 and HTTP 5xx errors with bounded exponential backoff.
- Do not treat HTTP 4xx (except 408/429) as transient.
- Do not retry forever. Keep a bounded total elapsed-time budget.
- Record DNS resolution, TCP/TLS connect result, HTTP status, final URL, downloaded byte count, and response ETag/Last-Modified where present.
- On successful download, require non-zero size, validate PBF magic/header with the appropriate parser, and record SHA-256. Never reuse a partial .pbf left by a failed curl.
- Preserve the exact PBF checksum and source URL in build provenance so the same-source rebuild and restriction-accounting reconciliation are meaningful.
- A mirror is only acceptable when it is an authoritative Geofabrik endpoint or a verified mirror with identical source PBF checksum. Do not silently switch extract scope or date.
- Do not download a replacement dataset from an arbitrary CDN or external user upload without verifying its origin and checksum.

## Concurrent work while the data source is unavailable

Continue source-independent tasks: patch contract tests, schemaVersion 3 compatibility checks against already built artifacts, package integrity checker work, Safari field-test documentation, and metadata consistency checks. Do not regenerate or modify the source PBF simply to bypass an unavailable host.

## Runtime-only fallback using an existing verified build artifact

- If the source build fails specifically because `download.geofabrik.de` cannot resolve or establish a connection (curl exit 6, 7 or 28), CI may reuse the existing Chiba package artifact from successful workflow run `49574384831`.
- That artifact was built from the dated public Geofabrik extract `kanto-261214.osm.pbf` (2026-12-14). It is one snapshot older than the `kanto-261215.osm.pbf` requested by the current build.
- The fallback is strictly for applying the current runtime patches, validating PMTiles streaming against a real Chiba archive, and producing a clearly labelled iPhone test package. The workflow records the original artifact run, source commit and PBF date in `build-report.json`.
- This fallback does not count as a fresh OSM rebuild, does not update the dataset, and is not used for claims about current OSM freshness. A new source build remains pending until the official current Geofabrik extract can be downloaded.
- All other build failures remain fatal; the workflow does not substitute stale data for parser, integrity, or code failures.
