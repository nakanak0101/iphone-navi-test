#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WRAPPER="$ROOT/tools/ci/curl-retry-wrapper.sh"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

cat > "$TMP/fake-curl" <<'FAKE'
#!/usr/bin/env bash
if [[ " $* " == *" --write-out "* ]]; then
  printf '%s\n' "$@" > "$CAPTURE_RESOLVE"
  printf 'HTTP/1.1 302 Found\nAccept-Ranges: bytes\nEFFECTIVE_URL:%s' "$RESOLVED_URL"
else
  printf '%s\n' "$@" > "$CAPTURE_ARGS"
fi
FAKE
chmod +x "$TMP/fake-curl"

LATEST_URL="https://download.geofabrik.de/asia/japan/kanto-latest.osm.pbf"
DATED_URL="https://download.geofabrik.de/asia/japan/kanto-261215.osm.pbf"

# Large PBF download: resolve the latest alias once, then pin its dated asset.
CAPTURE_ARGS="$TMP/download.args" \
CAPTURE_RESOLVE="$TMP/resolve.args" \
RESOLVED_URL="$DATED_URL" \
REAL_CURL_PATH="$TMP/fake-curl" \
  bash "$WRAPPER" --fail --location --output "$TMP/kanto.pbf" --max-time 1800 "$LATEST_URL"

for expected in --connect-timeout 30 --max-time 5400 --continue-at - "$DATED_URL"; do
  grep -Fx -- "$expected" "$TMP/download.args" >/dev/null || {
    echo "Missing expected transfer option or pinned URL: $expected" >&2
    exit 1
  }
done
for forbidden in --retry --retry-all-errors --retry-delay "$LATEST_URL"; do
  if grep -Fx -- "$forbidden" "$TMP/download.args" >/dev/null; then
    echo "Unexpected curl-internal retry option or unpinned latest URL: $forbidden" >&2
    exit 1
  fi
done
for expected in --head --location --connect-timeout 30 --max-time 60 --write-out 'EFFECTIVE_URL:%{url_effective}' "$LATEST_URL"; do
  grep -Fx -- "$expected" "$TMP/resolve.args" >/dev/null || {
    echo "Missing expected redirect-resolution argument: $expected" >&2
    exit 1
  }
done
[[ $(grep -cFx -- "--max-time" "$TMP/download.args") -eq 1 ]] || {
  echo "The old 30-minute timeout must be removed" >&2
  exit 1
}
timeout_line=$(grep -nFx -- "--max-time" "$TMP/download.args" | cut -d: -f1)
url_line=$(grep -nFx -- "$DATED_URL" "$TMP/download.args" | cut -d: -f1)
[[ "$timeout_line" -lt "$url_line" ]] || {
  echo "Transfer options must appear before the pinned URL" >&2
  exit 1
}

# A metadata-only request remains single-shot and must not receive resume.
CAPTURE_ARGS="$TMP/head.args" REAL_CURL_PATH="$TMP/fake-curl" \
  bash "$WRAPPER" --head "$LATEST_URL"
if grep -Fx -- "--continue-at" "$TMP/head.args" >/dev/null; then
  echo "HEAD request must not receive --continue-at" >&2
  exit 1
fi
if grep -Fx -- "--write-out" "$TMP/head.args" >/dev/null; then
  echo "HEAD preflight must not trigger nested redirect resolution" >&2
  exit 1
fi

# Unrelated small asset requests must pass through unchanged.
CAPTURE_ARGS="$TMP/other.args" REAL_CURL_PATH="$TMP/fake-curl" \
  bash "$WRAPPER" --fail --location "https://example.com/vendor.js"
printf '%s\n' --fail --location "https://example.com/vendor.js" > "$TMP/expected.args"
cmp "$TMP/expected.args" "$TMP/other.args"

echo "PASS: Geofabrik latest URL is pinned to a dated asset; retries use fresh resume offsets; unrelated curl requests remain unchanged"
\n%{url_effective}' "$LATEST_URL"; do
  grep -Fx -- "$expected" "$TMP/resolve.args" >/dev/null || {
    echo "Missing expected redirect-resolution argument: $expected" >&2
    exit 1
  }
done
[[ $(grep -cFx -- "--max-time" "$TMP/download.args") -eq 1 ]] || {
  echo "The old 30-minute timeout must be removed" >&2
  exit 1
}
timeout_line=$(grep -nFx -- "--max-time" "$TMP/download.args" | cut -d: -f1)
url_line=$(grep -nFx -- "$DATED_URL" "$TMP/download.args" | cut -d: -f1)
[[ "$timeout_line" -lt "$url_line" ]] || {
  echo "Transfer options must appear before the pinned URL" >&2
  exit 1
}

# A metadata-only request remains single-shot and must not receive resume.
CAPTURE_ARGS="$TMP/head.args" REAL_CURL_PATH="$TMP/fake-curl" \
  bash "$WRAPPER" --head "$LATEST_URL"
if grep -Fx -- "--continue-at" "$TMP/head.args" >/dev/null; then
  echo "HEAD request must not receive --continue-at" >&2
  exit 1
fi
if grep -Fx -- "--write-out" "$TMP/head.args" >/dev/null; then
  echo "HEAD preflight must not trigger nested redirect resolution" >&2
  exit 1
fi

# Unrelated small asset requests must pass through unchanged.
CAPTURE_ARGS="$TMP/other.args" REAL_CURL_PATH="$TMP/fake-curl" \
  bash "$WRAPPER" --fail --location "https://example.com/vendor.js"
printf '%s\n' --fail --location "https://example.com/vendor.js" > "$TMP/expected.args"
cmp "$TMP/expected.args" "$TMP/other.args"

echo "PASS: Geofabrik latest URL is pinned to a dated asset; retries use fresh resume offsets; unrelated curl requests remain unchanged"
