#!/usr/bin/env python3
from __future__ import annotations

import gzip
import json
import math
import sys
from pathlib import Path


def load_gzip_json(path: Path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def validate_records(name: str, records: list[dict], require_name: bool) -> None:
    if not records:
        raise AssertionError(f"{name}: record list is empty")
    ids = [str(item.get("id", "")) for item in records]
    if any(not value for value in ids):
        raise AssertionError(f"{name}: an entry has no ID")
    if len(ids) != len(set(ids)):
        raise AssertionError(f"{name}: duplicate IDs found")
    for index, item in enumerate(records):
        lon, lat = item.get("lon"), item.get("lat")
        if not isinstance(lon, (int, float)) or not isinstance(lat, (int, float)):
            raise AssertionError(f"{name}: non-numeric coordinates at item {index}")
        if not math.isfinite(lon) or not math.isfinite(lat):
            raise AssertionError(f"{name}: non-finite coordinates at item {index}")
        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
            raise AssertionError(f"{name}: out-of-range coordinates at item {index}")
        if require_name and not str(item.get("name") or "").strip():
            raise AssertionError(f"{name}: POI without display name at item {index}")


def poi_text(item: dict) -> str:
    tags = item.get("tags") or {}
    values = [item.get("name") or ""]
    for key in ("name:ja", "name:ja-Hira", "name:ja-Latn", "alt_name", "official_name"):
        values.append(tags.get(key) or "")
    return " ".join(str(value) for value in values)


def address_text(item: dict) -> str:
    fields = ("city", "street", "place", "house_number", "postcode", "name")
    return " ".join(str(item.get(field) or "") for field in fields)


def count_matches(records: list[dict], query: str, render) -> int:
    return sum(1 for item in records if query in render(item))


def main() -> int:
    if len(sys.argv) != 4:
        raise SystemExit(
            "Usage: real-chiba-search-data.py <poi.json.gz> <addresses.json.gz> <build-report.json>"
        )
    poi_path, address_path, report_path = map(Path, sys.argv[1:])
    poi = load_gzip_json(poi_path)
    addresses = load_gzip_json(address_path)
    report = json.loads(report_path.read_text(encoding="utf-8"))

    if not isinstance(poi, list) or not isinstance(addresses, list):
        raise AssertionError("POI and address payloads must be JSON arrays")
    validate_records("POI", poi, require_name=True)
    validate_records("addresses", addresses, require_name=False)

    if len(poi) != report.get("pois"):
        raise AssertionError(f"POI count differs from build report: {len(poi)} != {report.get('pois')}")
    if report.get("region") != "chiba":
        raise AssertionError("Unexpected build-report region")

    poi_queries = {
        "千葉駅": 50,
        "幕張": 400,
        "まくはり": 40,
    }
    address_queries = {
        "千葉駅": 20,
        "幕張": 100,
        "まくはり": 1,
        "千葉市": 1200,
    }
    poi_counts = {q: count_matches(poi, q, poi_text) for q in poi_queries}
    address_counts = {q: count_matches(addresses, q, address_text) for q in address_queries}

    for query, minimum in poi_queries.items():
        if poi_counts[query] < minimum:
            raise AssertionError(f"POI search coverage too low for {query}: {poi_counts[query]} < {minimum}")
    for query, minimum in address_queries.items():
        if address_counts[query] < minimum:
            raise AssertionError(
                f"Address search coverage too low for {query}: {address_counts[query]} < {minimum}"
            )

    print(json.dumps({
        "pass": True,
        "poiCount": len(poi),
        "addressCount": len(addresses),
        "poiUniqueIds": len({str(x["id"]) for x in poi}),
        "addressUniqueIds": len({str(x["id"]) for x in addresses}),
        "poiQueryMatches": poi_counts,
        "addressQueryMatches": address_counts,
        "coordinateValidation": "PASS",
        "gzipJsonParsing": "PASS"
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
