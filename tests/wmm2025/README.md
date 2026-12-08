# WMM2025 tests

Place dependency-free Node.js tests here. The CI workflow runs
`node --test tests/wmm2025/*.test.js`.

Tests must compare the numerical implementation to the published NOAA values,
including the published precision and documented altitude datum.
