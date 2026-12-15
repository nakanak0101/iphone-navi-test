#!/usr/bin/env python3
"""Loopback-only static server with HTTP byte-range support for PMTiles testing."""

from __future__ import annotations

import argparse
from email.utils import formatdate
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import sys
from typing import Optional, Tuple
from urllib.parse import unquote, urlsplit


class RangeStaticHandler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "iPhoneNaviTestRange/1.0"

    def __init__(self, *args, directory: Path, **kwargs):
        self._root = directory.resolve(strict=True)
        super().__init__(*args, directory=str(self._root), **kwargs)

    def _safe_file(self) -> Optional[Path]:
        raw_path = unquote(urlsplit(self.path).path)
        if "\x00" in raw_path:
            return None
        # Treat backslashes as separators too, so Windows traversal is rejected.
        parts = [part for part in raw_path.replace("\\", "/").split("/") if part not in ("", ".")]
        if any(part == ".." for part in parts):
            return None
        candidate = self._root.joinpath(*parts)
        try:
            candidate = candidate.resolve(strict=True)
            candidate.relative_to(self._root)
            if candidate.is_dir():
                candidate = (candidate / "index.html").resolve(strict=True)
                candidate.relative_to(self._root)
            if not candidate.is_file():
                return None
            return candidate
        except (OSError, ValueError):
            # Includes missing paths and symlinks which resolve outside the package.
            return None

    @staticmethod
    def _parse_range(value: str, size: int) -> Optional[Tuple[int, int]]:
        if not value.startswith("bytes=") or "," in value:
            return None
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", value.strip())
        if not match:
            return None
        first, last = match.groups()
        if not first and not last:
            return None
        if not first:
            suffix = int(last)
            if suffix <= 0 or size <= 0:
                return None
            return max(0, size - suffix), size - 1
        start = int(first)
        if start >= size:
            return None
        end = int(last) if last else size - 1
        if end < start:
            return None
        return start, min(end, size - 1)

    def _serve_file(self, send_body: bool) -> None:
        path = self._safe_file()
        if path is None:
            self.send_error(404, "File not found")
            return

        try:
            stream = path.open("rb")
            file_stat = os.fstat(stream.fileno())
        except OSError:
            self.send_error(404, "File not found")
            return

        size = file_stat.st_size
        last_modified = formatdate(file_stat.st_mtime, usegmt=True)
        etag = f'"{file_stat.st_mtime_ns:x}-{size:x}"'
        range_header = self.headers.get("Range")
        if_range = self.headers.get("If-Range")
        if range_header and if_range and if_range.strip() not in (etag, last_modified):
            # If-Range mismatch means the client must receive the complete current file.
            range_header = None

        start, end = 0, size - 1
        status = 200
        if range_header:
            parsed = self._parse_range(range_header, size)
            if parsed is None:
                stream.close()
                self.send_response(416)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            start, end = parsed
            status = 206

        length = max(0, end - start + 1)
        self.send_response(status)
        self.send_header("Content-Type", self.guess_type(str(path)))
        self.send_header("Content-Length", str(length))
        self.send_header("Last-Modified", last_modified)
        self.send_header("ETag", etag)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("X-Content-Type-Options", "nosniff")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()

        if send_body:
            try:
                stream.seek(start)
                remaining = length
                while remaining:
                    chunk = stream.read(min(256 * 1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                stream.close()
        else:
            stream.close()

    def do_GET(self) -> None:
        self._serve_file(send_body=True)

    def do_HEAD(self) -> None:
        self._serve_file(send_body=False)

    def log_message(self, format_string: str, *args) -> None:
        message = format_string % args
        # Sanitize control characters because this server is reachable via a tunnel.
        message = "".join(char if char.isprintable() else "?" for char in message)
        sys.stderr.write("%s - %s\n" % (self.address_string(), message))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--port", required=True, type=int, help="Use 0 only for an ephemeral test port")
    args = parser.parse_args()

    if not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")
    try:
        root = args.directory.resolve(strict=True)
    except OSError as exc:
        parser.error(f"--directory cannot be resolved: {exc}")
    if not root.is_dir():
        parser.error("--directory must be an existing directory")

    handler = partial(RangeStaticHandler, directory=root)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    server.daemon_threads = True
    actual_port = server.server_address[1]
    print(f"READY http://127.0.0.1:{actual_port}/ (Range requests enabled; loopback only)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping iPhone NAVI test server.", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
