# Chiba PMTiles offline range validation

This workflow validates the already generated Chiba package artifact without rebuilding OSM data or contacting Geofabrik. It is deliberately read-only with respect to production assets and does not deploy Pages.

## Required behavior

- Download the existing `chiba-experiment-package` artifact from successful Run #48167490739.
- Extract to a temporary path only; never write into the repository working tree.
- Verify ZIP integrity and locate exactly one Chiba PMTiles archive.
- Verify PMTiles v3 structure using pinned `go-pmtiles@v1.31.2`.
- Record PMTiles byte size and SHA-256.
- Use the exact browser-side PMTiles JS package version from the built artifact. The workflow should identify it from asset inventory / script manifest and print the exact filename and version or integrity metadata.
- In a Node test, open the same archive through a Blob-backed Source exposing `getBytes(offset,length,signal,etag)`; assert that the first read is exactly the 127-byte header, subsequent reads match the PMTiles header-declared root/metadata ranges, and repeated z/x/y reads do not cause a full-file read.
- Use a fixture with the actual archive to request a fixed deterministic set of z/x/y coordinates in Chiba. Record per-request byte ranges, cumulative unique bytes, number of reads and total archive size. The acceptance check is that unique bytes read are strictly less than full archive size and no read covers the entire archive.
- Compare every returned Blob slice byte-for-byte against the corresponding archive slice. Reject out-of-bounds ranges and cancellation.
- Separately validate a local offline Source backed by the same Blob / IndexedDB Blob member: after switching off the network, the same tile bytes must be returned without network fetch.

## Constraints

- If the stored Artifact has expired, fail with an explicit message. Do not silently rebuild OSM data.
- Do not rely on a new PMTiles parser in this repository. Reuse the official PMTiles JS reader from the artifact.
- If the exact PMTiles JS dependency or version cannot be identified, stop before tile requests and report the missing dependency rather than substituting a floating npm latest.
- This workflow does not claim Safari heap or iPhone performance measurements. That remains a separate manual device gate.
- No PR #2 update, merge, Pages upload or deployment.
