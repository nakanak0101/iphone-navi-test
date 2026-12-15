#!/usr/bin/env python3
"""Exercise the loopback static server's byte-range and path-safety behavior."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.error import HTTPError
from urllib.request import Request, urlopen\nfrom typing import Optional

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "tools" / "iphone-test-https" / "range_static_server.py"


def request(url: str, method: str = "GET", range_header: Optional[str] = None):
    headers = {}
    if range_header is not None:
        headers["Range"] = range_header
    req = Request(url, headers=headers, method=method)
    try:
        with urlopen(req, timeout=5) as response:
            return response.status, response.headers, response.read()
    except HTTPError as exc:
        body = exc.read()
        return exc.code, exc.headers, body


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="navi-range-server-") as temp:
        root = Path(temp)
        payload = bytes(range(256)) * 8192  # 2 MiB deterministic test file
        (root / "index.html").write_text("<!doctype html><title>fixture</title>", encoding="utf-8")
        (root / "chiba.pmtiles").write_bytes(payload)
        outside = root.parent / (root.name + "-outside.txt")
        outside.write_text("must not be served", encoding="utf-8")
        link = root / "outside-link.txt"
        try:
            link.symlink_to(outside)
            has_symlink = True
        except (OSError, NotImplementedError):
            has_symlink = False

        proc = subprocess.Popen(
            [sys.executable, str(SERVER), "--directory", str(root), "--port", "0"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            ready = proc.stdout.readline() if proc.stdout else ""
            if not ready.startswith("READY http://127.0.0.1:"):
                stderr = proc.stderr.read() if proc.stderr else ""
                raise RuntimeError(f"Range server did not start: {ready!r} {stderr}")
            base = ready.split()[1].rstrip("/")
            file_url = base + "/chiba.pmtiles"

            status, headers, body = request(file_url)
            assert status == 200, status
            assert len(body) == len(payload), len(body)
            assert body == payload
            assert headers.get("Accept-Ranges") == "bytes"

            status, headers, body = request(file_url, range_header="bytes=123-456")
            assert status == 206, status
            assert headers.get("Content-Range") == f"bytes 123-456/{len(payload)}"
            assert body == payload[123:457]

            status, headers, body = request(file_url, range_header="bytes=1048576-")
            assert status == 206, status
            assert body == payload[1048576:]
            assert headers.get("Content-Length") == str(len(payload) - 1048576)

            status, headers, body = request(file_url, range_header="bytes=-333")
            assert status == 206, status
            assert body == payload[-333:]
            assert headers.get("Content-Range") == f"bytes {len(payload)-333}-{len(payload)-1}/{len(payload)}"

            status, headers, body = request(file_url, method="HEAD")
            assert status == 200, status
            assert body == b""
            assert headers.get("Content-Length") == str(len(payload))

            status, headers, body = request(file_url, method="HEAD", range_header="bytes=0-15")
            assert status == 206, status
            assert body == b""
            assert headers.get("Content-Range") == f"bytes 0-15/{len(payload)}"

            for invalid in ("bytes=99999999-", "bytes=7-3", "bytes=-0", "bytes=0-1,4-5"):
                status, headers, body = request(file_url, range_header=invalid)
                assert status == 416, (invalid, status)
                assert headers.get("Content-Range") == f"bytes */{len(payload)}"

            status, _, _ = request(base + "/%2e%2e/" + outside.name)
            assert status == 404, status
            if has_symlink:
                status, _, _ = request(base + "/outside-link.txt")
                assert status == 404, status

            print("PASS: loopback static server returns correct 200/206/416 responses, HEAD metadata, and blocks path/symlink escape")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
            if outside.exists():\n                outside.unlink()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
