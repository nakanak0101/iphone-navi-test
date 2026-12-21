#!/usr/bin/env bash
set -euo pipefail
# The local HTTP fixture must exercise redirect/resume logic, not a public-source override.
unset GEOFABRIK_KANTO_PBF_URL || true

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WRAPPER="$ROOT/tools/ci/curl-retry-wrapper.sh"
TMP="$(mktemp -d)"
SERVER_PID=""
cleanup() {
  if [[ -n "$SERVER_PID" ]]; then
    kill "$SERVER_PID" 2>/dev/null || true
    wait "$SERVER_PID" 2>/dev/null || true
  fi
  rm -rf "$TMP"
}
trap cleanup EXIT

PYTHON="$(command -v python3 || command -v python)"
if [[ -z "$PYTHON" ]]; then
  echo "Python 3 is required for the local Range test" >&2
  exit 1
fi
CURL="$(command -v curl)"
if [[ -z "$CURL" ]]; then
  echo "curl is required for the local Range test" >&2
  exit 1
fi
test -f "$WRAPPER"

SOURCE="$TMP/kanto-source.bin"
OUTPUT="$TMP/kanto-latest.osm.pbf"
PORT_FILE="$TMP/port"
RANGE_LOG="$TMP/ranges.log"
PATH_LOG="$TMP/paths.log"

"$PYTHON" - "$SOURCE" <<'PY'
from pathlib import Path
import sys
# A deterministic 6 MiB fixture; no external data or network is used.
Path(sys.argv[1]).write_bytes(bytes(range(256)) * (6 * 4096))
PY
head -c 1048576 "$SOURCE" > "$OUTPUT"

cat > "$TMP/range_server.py" <<'PY'
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import re
import socket
import sys

source = Path(sys.argv[1]).read_bytes()
port_file = Path(sys.argv[2])
range_log = Path(sys.argv[3])
path_log = Path(sys.argv[4])

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    request_count = 0

    def do_HEAD(self):
        if self.path == "/kanto-latest.osm.pbf":
            self.send_response(302)
            self.send_header("Location", "/kanto-20261215.osm.pbf")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path == "/kanto-20261215.osm.pbf":
            self.send_response(200)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(len(source)))
            self.end_headers()
            return
        self.send_error(404)

    def do_GET(self):
        if self.path != "/kanto-20261215.osm.pbf":
            self.send_error(404)
            return
        type(self).request_count += 1
        with path_log.open("a", encoding="ascii") as stream:
            stream.write(self.path + "\n")
        range_header = self.headers.get("Range", "")
        with range_log.open("a", encoding="ascii") as stream:
            stream.write((range_header or "NO_RANGE") + "\n")

        start = 0
        if range_header:
            match = re.fullmatch(r"bytes=(\d+)-", range_header)
            if not match:
                self.send_error(416)
                return
            start = int(match.group(1))
        if start >= len(source):
            self.send_error(416)
            return

        self.send_response(206 if range_header else 200)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(len(source) - start))
        if range_header:
            self.send_header("Content-Range", f"bytes {start}-{len(source)-1}/{len(source)}")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

        if type(self).request_count in (1, 3):
            # Interrupt both test transfers after 128 KiB. The first starts
            # from a seeded partial file; the second starts with no output file.
            try:
                self.wfile.write(source[start:start + 131072])
                self.wfile.flush()
                self.connection.shutdown(socket.SHUT_RDWR)
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                self.connection.close()
            return

        self.wfile.write(source[start:])

    def log_message(self, *_args):
        pass

server = HTTPServer(("127.0.0.1", 0), Handler)
port_file.write_text(str(server.server_address[1]), encoding="ascii")
server.serve_forever()
PY

"$PYTHON" "$TMP/range_server.py" "$SOURCE" "$PORT_FILE" "$RANGE_LOG" "$PATH_LOG" &
SERVER_PID=$!

for _ in $(seq 1 100); do
  [[ -s "$PORT_FILE" ]] && break
  sleep 0.05
done
if [[ ! -s "$PORT_FILE" ]]; then
  echo "Local Range server did not start" >&2
  exit 1
fi
PORT="$(cat "$PORT_FILE")"
URL="http://127.0.0.1:$PORT/kanto-latest.osm.pbf"

# The first response is intentionally cut short; wrapper retry must resume
# from the partial output file rather than restart from byte zero.
timeout 40s env REAL_CURL_PATH="$CURL" bash "$WRAPPER" \
  --fail --silent --show-error --location --output "$OUTPUT" --max-time 1800 "$URL"

echo "Local resume test byte counts: source=$(wc -c < "$SOURCE") output=$(wc -c < "$OUTPUT")"
echo "Observed request paths:"
cat "$PATH_LOG"
echo "Observed request Range headers:"
cat "$RANGE_LOG"
if ! cmp -s "$SOURCE" "$OUTPUT"; then
  echo "Downloaded output differs from source; first differing bytes:" >&2
  cmp -l "$SOURCE" "$OUTPUT" | head -5 || true
  exit 1
fi

# Also verify a brand-new download starts without a Range header, then resumes
# from the bytes already written when its first response is interrupted.
FRESH_OUTPUT="$TMP/kanto-fresh.pbf"
timeout 40s env REAL_CURL_PATH="$CURL" bash "$WRAPPER" \
  --fail --silent --show-error --location --output "$FRESH_OUTPUT" --max-time 1800 "$URL"
if ! cmp -s "$SOURCE" "$FRESH_OUTPUT"; then
  echo "Fresh download differs from source" >&2
  exit 1
fi

"$PYTHON" - "$RANGE_LOG" "$PATH_LOG" <<'PY'
from pathlib import Path
import re
import sys
lines = Path(sys.argv[1]).read_text(encoding="ascii").splitlines()
paths = Path(sys.argv[2]).read_text(encoding="ascii").splitlines()
if paths != ["/kanto-20261215.osm.pbf"] * 4:
    raise SystemExit(f"Downloads did not stay on the pinned dated asset: {paths!r}")
expected_prefix = ["bytes=1048576-", "bytes=1179648-", "NO_RANGE", "bytes=131072-"]
if lines != expected_prefix:
    raise SystemExit(f"Unexpected Range request sequence: {lines!r}")
partial_start = int(re.fullmatch(r"bytes=(\d+)-", lines[0]).group(1))
resumed_start = int(re.fullmatch(r"bytes=(\d+)-", lines[1]).group(1))
fresh_resumed_start = int(re.fullmatch(r"bytes=(\d+)-", lines[3]).group(1))
if partial_start != 1048576 or resumed_start <= partial_start:
    raise SystemExit(f"Seeded partial file did not resume from the advanced offset: {lines!r}")
if fresh_resumed_start != 131072:
    raise SystemExit(f"Fresh download did not resume from byte 131072: {lines!r}")
print("PASS: seeded partial and fresh downloads both resumed from the correct local HTTP Range offsets")
PY
