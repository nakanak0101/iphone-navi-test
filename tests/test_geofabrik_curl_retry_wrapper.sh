#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WRAPPER="$ROOT/tools/ci/curl-retry-wrapper.sh"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

cat > "$TMP/fake-curl" <<'FAKE'
#!/usr/bin/env bash
printf '%s\\n' "$@" > "$CAPTURE_ARGS"
FAKE
chmod +x "$TMP/fake-curl"

# Large PBF download: the wrapper replaces the shorter timeout and delegates
# retries to fresh curl processes so the resume offset can be recalculated.
CAPTURE_ARGS="$TMP/download.args" REAL_CURL_PATH="$TMP/fake-curl" \
  bash "$WRAPPER" --fail --location --output "$TMP/kanto.pbf" --max-time 1800 \
  "https://download.geofabrik.de/asia/japan/kanto-latest.osm.pbf"
for expected in --connect-timeout 30 --max-time 5400 --continue-at -; do
  grep -Fx -- "$expected" "$TMP/download.args" >/dev/null || {
    echo "Missing expected transfer option: $expected" >&2
    exit 1
  }
done
for forbidden in --retry --retry-all-errors --retry-delay; do
  if grep -Fx -- "$forbidden" "$TMP/download.args" >/dev/null; then
    echo "Curl-internal retries must be removed; wrapper owns retry loop: $forbidden" >&2
    exit 1
  fi
done
[[ $(grep -cFx -- "--max-time" "$TMP/download.args") -eq 1 ]] || {
  echo "The old 30-minute timeout must be removed" >&2
  exit 1
}
timeout_line=$(grep -nFx -- "--max-time" "$TMP/download.args" | cut -d: -f1)
url_line=$(grep -nF "https://download.geofabrik.de/asia/japan/kanto-latest.osm.pbf" "$TMP/download.args" | cut -d: -f1)
[[ "$timeout_line" -lt "$url_line" ]] || {
  echo "Transfer options must appear before the URL" >&2
  exit 1
}

# A metadata-only request must not receive --continue-at.
CAPTURE_ARGS="$TMP/head.args" REAL_CURL_PATH="$TMP/fake-curl" \
  bash "$WRAPPER" --head "https://download.geofabrik.de/asia/japan/kanto-latest.osm.pbf"
if grep -Fx -- "--continue-at" "$TMP/head.args" >/dev/null; then
  echo "HEAD request must not receive --continue-at" >&2
  exit 1
fi

# Unrelated small asset requests must pass through unchanged.
CAPTURE_ARGS="$TMP/other.args" REAL_CURL_PATH="$TMP/fake-curl" \
  bash "$WRAPPER" --fail --location "https://example.com/vendor.js"
printf '%s\\n' --fail --location "https://example.com/vendor.js" > "$TMP/expected.args"
cmp "$TMP/expected.args" "$TMP/other.args"

echo "PASS: Geofabrik uses bounded process-level resume retries; other curl requests remain unchanged"
