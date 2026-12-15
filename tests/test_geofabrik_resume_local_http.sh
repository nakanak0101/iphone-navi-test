#!/usr/bin/env bash
set -euo pipefail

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
test -x "$WRAPPER"

SOURCE="$TMP/kanto-source.bin"
OUTPUT="$TMP/kanto-latest.osm.pbf"
PORT_FILE="$TMP/port"
RANGE_LOG="$TMP/ranges.log"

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

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    request_count = 0

    def do_GET(self):
        if self.path != "/kanto-latest.osm.pbf":
            self.send_error(404)
            return
        type(self).request_count += 1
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

        if type(self).request_count == 1:
            # Deliberately break the first resumed response after 128 KiB.
            # curl must retry and request the remaining bytes from the new offset.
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

"$PYTHON" "$TMP/range_server.py" "$SOURCE" "$PORT_FILE" "$RANGE_LOG" &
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
echo "Observed request Range headers:"
cat "$RANGE_LOG"
if ! cmp -s "$SOURCE" "$OUTPUT"; then
  echo "Downloaded output differs from source; first differing bytes:" >&2
  cmp -l "$SOURCE" "$OUTPUT" | head -5 || true
  exit 1
fi
"$PYTHON" - "$RANGE_LOG" <<'PY'
from pathlib import Path
import re
import sys
lines = Path(sys.argv[1]).read_text(encoding="ascii").splitlines()
if len(lines) < 2:
    raise SystemExit(f"Expected a retry request after the interrupted response; got {lines!r}")
starts = []
for line in lines:
    match = re.fullmatch(r"bytes=(\d+)-", line)
    if not match:
        raise SystemExit(f"Expected a byte Range request, got {line!r}")
    starts.append(int(match.group(1)))
if starts[0] != 1048576:
    raise SystemExit(f"First request did not resume the seeded partial file: {starts!r}")
if starts[1] <= starts[0]:
    raise SystemExit(f"Retry did not resume beyond the first partial response: {starts!r}")
print(f"PASS: curl resumed the interrupted local PBF response at byte {starts[1]}; final file matches source")
PY
