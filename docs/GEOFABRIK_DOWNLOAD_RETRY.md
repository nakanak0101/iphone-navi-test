# Geofabrik Kanto download retry policy

The PR #16 Actions run passed the source, patcher, regression, Safe Mode, chunk-integrity, restriction, and static validation steps, then failed while downloading the approximately 506 MiB Kanto PBF. The transfer had received approximately 371 MiB (73%) when curl hit a 30-minute operation timeout. No Chiba routing outputs had been created at that point.

The CI-only wrapper in `tools/ci/curl-retry-wrapper.sh` is added to the PATH only for the Chiba build command. It detects the Kanto PBF URL, appends:

- `--retry 4 --retry-all-errors --retry-delay 5`
- `--connect-timeout 30 --max-time 5400`
- `--continue-at -` for file-download requests, so curl can continue from an existing partial output file.

Other curl requests pass through unchanged. HEAD requests do not get the resume flag. The workflow job still has a finite 120-minute timeout, so this is bounded retry/resume behavior rather than an unlimited wait.

The fake-curl regression test runs without Internet access and checks that:
1. Kanto PBF downloads receive retry and resume options.
2. HEAD requests do not receive the resume option.
3. unrelated assets retain their original curl arguments.

This is a CI transport reliability improvement only. It does not alter the OSM data, routing graph logic, package format, or runtime. The external Geofabrik endpoint can still fail; a successful build and complete package artifact are required before an iPhone test.
