#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WRAPPER="$ROOT/tools/ci/curl-retry-wrapper.sh"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

cat > "$TMP/fake-curl" <<'FAKE'
#!/usr/bin/env bash
if [[ " $* " == *" --write-out "* ]]; then
  printf '%s\\n' "$@" > "$CAPTURE_RESOLVE"
  printf '%s' "$RESOLVED_URL"
else
  printf '%s\\n' "$@" > "$CAPTURE_ARGS"
fi
FAKE
chmod +x "$TMP/fake-curl"

LATEST_URL="https://download.geofabrik.de/asia/japan/kanto-latest.osm.pbf"
DATED_URL="https://download.geofabrik.de/asia/japan/kanto-261215.osm.pbf"

CAPTURE_ARGS="$TMP/download.args" \
CAPTURE_RESOLVE="$TMP/resolve.args" \
RESOLVED_URL="$DATED_URL" \
REAL_CURL_PATH="$TMP/fake-curl" \
  bash "$WRAPPER" --fail --location --output "$TMP/kanto.pbf" --max-time 1800 "$LATEST_URL"

assert_pair() {
  local file="$1" option="$2" value="$3"
  if ! awk -v opt="$option" -v val="$value" '
    previous == opt && $0 == val { found=1 }
    { previous=$0 }
    END { exit !found }
  ' "$file"; then
    echo "Missing expected option/value pair: $option $value" >&2
    echo "Captured arguments:" >&2
    cat "$file" >&2
    exit 1
  fi
}

assert_pair "$TMP/download.args" --connect-timeout 30
assert_pair "$TMP/download.args" --max-time 5400
assert_pair "$TMP/download.args" --continue-at -
grep -Fqx -- "$DATED_URL" "$TMP/download.args" || {
  echo "Missing pinned dated URL: $DATED_URL" >&2; cat "$TMP/download.args" >&2; exit 1;
}
if grep -Fqx -- "$LATEST_URL" "$TMP/download.args"; then
  echo "Latest URL must not be used for the transfer after resolving it" >&2; exit 1
fi
for forbidden in --retry --retry-all-errors --retry-delay --retry-max-time; do
  if grep -Fqx -- "$forbidden" "$TMP/download.args"; then
    echo "Curl-internal retry option must be absent: $forbidden" >&2; exit 1
  fi
done
[[ $(grep -Fxc -- --max-time "$TMP/download.args") -eq 1 ]] || {
  echo "The original shorter timeout was not replaced exactly once" >&2; exit 1;
}
timeout_line=$(grep -nFx -- --max-time "$TMP/download.args" | cut -d: -f1)
url_line=$(grep -nFx -- "$DATED_URL" "$TMP/download.args" | cut -d: -f1)
[[ "$timeout_line" -lt "$url_line" ]]

for expected in --head --location --connect-timeout 30 --max-time 60 --write-out '%{url_effective}' "$LATEST_URL"; do
  grep -Fqx -- "$expected" "$TMP/resolve.args" || {
    echo "Missing redirect-resolution argument: $expected" >&2; cat "$TMP/resolve.args" >&2; exit 1;
  }
done

CAPTURE_ARGS="$TMP/head.args" REAL_CURL_PATH="$TMP/fake-curl" \
  bash "$WRAPPER" --head "$LATEST_URL"
if grep -Fqx -- --continue-at "$TMP/head.args" || grep -Fqx -- --write-out "$TMP/head.args"; then
  echo "HEAD request must remain a single metadata probe without resume or nested resolution" >&2
  exit 1
fi

CAPTURE_ARGS="$TMP/other.args" REAL_CURL_PATH="$TMP/fake-curl" \
  bash "$WRAPPER" --fail --location "https://example.com/vendor.js"
printf '%s\\n' --fail --location "https://example.com/vendor.js" > "$TMP/expected.args"
cmp "$TMP/expected.args" "$TMP/other.args"

echo "PASS: dated URL pinning, paired timeout/resume options, HEAD behavior, and unrelated curl passthrough"
