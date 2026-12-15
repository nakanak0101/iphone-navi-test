# Geofabrik Kanto download retry policy

The previous PR #16 Actions run passed the source, patcher, regression, Safe Mode, chunk-integrity, restriction, and static validation steps, then failed while downloading the approximately 506 MiB Kanto PBF. The transfer had received approximately 371 MiB (73%) when curl hit a 30-minute operation timeout. No Chiba routing outputs had been created at that point.

Geofabrik documents that its `...-latest.osm.pbf` links redirect to version-specific dated files. Its download guidance recommends using the dated file name on slow or unreliable connections so the download can be resumed. References:
- [Geofabrik: download.geofabrik.de to use HTTP redirects for “latest” files](https://blog.geofabrik.de/)
- [Geofabrik download technical information](https://download.geofabrik.de/technical.html)

The CI-only wrapper in `tools/ci/curl-retry-wrapper.sh` is added to the PATH only for the Chiba build command. For a `kanto-latest.osm.pbf` request, it resolves the redirect once using a HEAD request and pins the resulting dated URL for the entire retry sequence. It applies a 30-second connect timeout and a 90-minute per-attempt ceiling.

For a file download, the wrapper runs up to five separate curl processes. After a failed transfer it waits five seconds, starts a fresh process, and passes `--continue-at -` again. A fresh process is important: curl's internal retry repeats the original Range offset within one process, whereas a new process recalculates the offset from the current partial output file. The pinned dated URL prevents a retry from appending bytes from a different release if the `latest` alias changes during the job. HEAD metadata probes are single-shot and never receive the resume option. Unrelated curl requests pass through unchanged.

Validation has two layers:
1. The fake-curl regression checks timeout replacement, one-time redirect resolution, dated URL pinning, process-level retry ownership, resume options, HEAD behavior, and unchanged unrelated requests.
2. The local HTTP regression starts a loopback-only test server. It redirects the `latest` alias to a synthetic dated file, seeds a partial output, deliberately interrupts a Range response, and checks that the next curl process requests the advanced byte offset. It also tests a brand-new download that is interrupted before completion. Both final files must match the source byte-for-byte. The test uses synthetic data and no external network.

The workflow job still has a finite 120-minute timeout. Five attempts are bounded, but an exceptionally slow transfer can still exhaust the workflow job budget. This is a transport reliability improvement only; it does not alter the OSM data, routing graph logic, package format, or runtime. A successful build and complete package artifact are still required before an iPhone test.
