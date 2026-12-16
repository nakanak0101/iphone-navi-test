#!/usr/bin/env python3
"""Record the exact dated Geofabrik PBF used by a fresh Chiba build."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys

PINNED_URL = re.compile(
    r"Geofabrik Kanto download pinned to dated asset URL:\s*"
    r"(?P<url>https://download\.geofabrik\.de/\S*/(?P<name>kanto-(?P<date>\d{6})\.osm\.pbf))"
)


def extract_source(build_log: str) -> dict[str, str]:
    matches = list(PINNED_URL.finditer(build_log))
    if not matches:
        raise ValueError("No dated Geofabrik Kanto PBF URL was recorded in the build log")
    # The build log may first contain a test-only official URL emitted by
    # the wrapper regression test. The actual build download happens later;
    # select the final official pin recorded in chronological log order.
    match = matches[-1]
    date_text = match.group("date")
    try:
        source_date = datetime.strptime("20" + date_text, "%Y%m%d").date().isoformat()
    except ValueError as exc:
        raise ValueError(f"Invalid PBF date in filename: {match.group('name')}") from exc
    return {
        "sourcePbf": match.group("name"),
        "sourcePbfDate": source_date,
        "sourcePbfUrl": match.group("url"),
    }


def record_provenance(build_log_path: Path, report_path: Path) -> dict:
    source = extract_source(build_log_path.read_text(encoding="utf-8", errors="replace"))
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report.get("region") != "chiba":
        raise ValueError("Build report region must be chiba")
    if report.get("dataSnapshot", {}).get("mode") == "reused-verified-build-artifact":
        raise ValueError("Refusing to label a reused fixture as a fresh PBF build")

    report["dataSnapshot"] = {
        "mode": "fresh-geofabrik-source-build",
        **source,
        "freshSourceBuild": True,
        "note": "PBF filename and URL were captured from the dated URL pinned by the Geofabrik download wrapper during this build."
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report["dataSnapshot"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-log", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    result = record_provenance(args.build_log, args.report)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
