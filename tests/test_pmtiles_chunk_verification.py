#!/usr/bin/env python3
"""Run PMTiles bounded-chunk verifier tests against the extracted production source."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--app-dir",required=True,type=Path)
    args=parser.parse_args()
    source=args.app_dir/"js"/"data-manager.js"
    if not source.is_file():
        raise FileNotFoundError(source)
    text=source.read_text(encoding="utf-8")
    for marker in ("async function verifyPmtilesChunks(blob,file,signal,onProgress=()=>{}){",
                   "function validateChunkIntegrityMetadata(file)",
                   "await verifyPmtilesChunks(blob,file,signal,onProgress)"):
        if marker not in text:
            raise AssertionError("Missing production PMTiles chunk verifier marker: "+marker)
    subprocess.run(["node",str(ROOT/"tests"/"pmtiles-chunk-verification.test.js"),str(source)],check=True)
    print("PASS: PMTiles chunk verification is wired into the extracted production data manager")


if __name__=="__main__":
    main()
