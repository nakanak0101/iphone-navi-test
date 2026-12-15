#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WRAPPER="$ROOT/tools/ci/curl-retry-wrapper.sh"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

cat > "$TMP/fake-curl" <<'FAKE'
#!/usr/bin/env bash
printf '%s\n' "$@" > "$CAPTURE_ARGS"
FAKE
chmod +x "$TMP/fake-curl"

# Large PBF download uses fresh process-level resume retries.
CAPTURE_ARGS="$TMP/download.args" REAL_CURL_PATH="$TMP/fake-curl" \
  bash "$WRAPPER" --fail --location --output "$TMP/kanto.pbf" --max-time 1800 \
  "https://download.geofabrik.de/asia/japan/kanto-latest.osm.pbf"
for pair in "--connect-timeout:30" "--max-time:5400" "--continue-at:-"; do
  option="${pair%%:*}"
  value="${pair#*:}"
  grep -Fqx -- "$option" "$TMP/download.args" || { echo "Missing option $option" >&2; exit 1; }
  grep -Fqx -- "$value" "$TMP/download.args" || { echo "Missing value $value" >&2; exit 1; }
done
for forbidden in --retry --retry-all-errors --retry-delay --retry-max-time; do
  if grep -Fqx -- "$forbidden" "$TMP/download.args"; then
    echo "Curl-internal retry option must be absent: $forbidden" >&2
    exit 1
  fi
done
[[ $(grep -Fxc -- "--max-time" "$TMP/download.args") -eq 1 ]]
timeout_line=$(grep -nFx -- "--max-time" "$TMP/download.args" | cut -d: -f1)
url_line=$(grep -nF "https://download.geofabrik.de/asia/japan/kanto-latest.osm.pbf" "$TMP/download.args" | cut -d: -f1)
[[ "$timeout_line" -lt "$url_line" ]]

# Metadata-only probes are single-shot and must not resume output.
CAPTURE_ARGS="$TMP/head.args" REAL_CURL_PATH="$TMP/fake-curl" \
  bash "$WRAPPER" --head "https://download.geofabrik.de/asia/japan/kanto-latest.osm.pbf"
if grep -Fqx -- "--continue-at" "$TMP/head.args"; then
  echo "HEAD request must not receive --continue-at" >&2
  exit 1
fi

# Non-Geofabrik transfers pass through byte-for-byte.
CAPTURE_ARGS="$TMP/other.args" REAL_CURL_PATH="$TMP/fake-curl" \
  bash "$WRAPPER" --fail --location "https://example.com/vendor.js"
printf '%s\n' --fail --location "https://example.com/vendor.js" > "$TMP/expected.args"
cmp "$TMP/expected.args" "$TMP/other.args"

echo "PASS: Geofabrik process-level resume options and unrelated curl passthrough"
