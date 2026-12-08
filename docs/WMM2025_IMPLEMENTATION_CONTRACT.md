# WMM2025 Offline Engine — implementation contract

Status: experimental, isolated; not imported by the production PWA.

## Objective
Calculate WMM2025 magnetic declination locally in JavaScript for compass true-north correction. Inputs are geodetic latitude/longitude, altitude, and a timestamp/date. The module must perform no network requests.

## Source of truth
- NOAA/NCEI WMM2025 coefficient file (WMM.COF), public-domain source material.
- NOAA/NCEI WMM2025 official test values (published PDF, Table 6 / test values).
- NOAA/NCEI WMM2025 technical report and official reference C implementation.
- The project must preserve source provenance and record a SHA-256 for the exact downloaded coefficient file.

## Numerical requirements
- Implement the full WMM2025 spherical-harmonic calculation; do not substitute a local approximation or a hard-coded declination.
- Parse and validate exactly one header, 90 coefficient records, then terminating records. Reject missing/duplicate/non-finite coefficients, incorrect epoch/model identity, malformed records, and incomplete coefficient sets.
- Transform WGS84 geodetic coordinates to the model's geocentric spherical coordinates exactly as the official reference implementation does. The NOAA test values use WGS84 ellipsoid heights.
- Evaluate secular variation using decimal year relative to the 2025.0 epoch.
- Return at least X/Y/Z, H/F, inclination, declination and annual variation where feasible; explicitly mark declination invalid where horizontal field is too small / undefined.
- Input range: latitude [-90, 90], longitude [-180, 180], finite altitude within NOAA's documented supported range once verified, and date within model validity.
- The NOAA model expires 2029-12-31. Do not silently extrapolate beyond that date. Reject unsupported dates.
- Decimal year conversion must use the actual length of the UTC calendar year (leap years included). Document whether timestamps are UTC.
- No fallback to a network API.

## Heading convention
NOAA declination D is east-positive, west-negative. True bearing = normalize(magnetic bearing + declination). Keep this correction independent from sensor ingestion. Reject stale/invalid/uncalibrated compass input upstream.

## Test strategy
- Import all official WMM2025 Table 6 point tests into a committed fixture, retaining test values at published precision.
- Compare at least the public X/Y/Z/H/F/I/D output with a tolerance derived from rounding of the published table (not arbitrary loose tolerance).
- Add date conversion tests for UTC leap/non-leap year and 2025.0 / 2027.5 test epochs.
- Add input validation tests (NaN, infinities, coordinate boundaries, out-of-range date, altitude).
- Add sign tests and the synthetic bearing correction tests (not to be presented as a Chiba measurement).
- CI tests must run with no network and no extra dependencies.

## Integration gate
Only after official reference-vector agreement, review and browser test may this be connected to Safari `webkitCompassHeading`. This experimental engine must not be imported by production application code, service worker, or release packaging until separately approved and device-tested.
