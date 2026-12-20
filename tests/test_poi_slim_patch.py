#!/usr/bin/env python3
"""Test the POI slimming patcher against the extracted V1.6.1 builder."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

patcher = Path(sys.argv[1]).resolve()
app_dir = Path(sys.argv[2]).resolve()
expected_keys = (
    "alt_name", "brand", "official_name", "short_name", "old_name",
    "name:ja", "name:ja-Hira", "name:ja_kana", "operator",
    "addr:province", "addr:state", "addr:city", "addr:suburb",
    "addr:quarter", "addr:district", "addr:place", "addr:street",
    "addr:housenumber", "postcode", "addr:postcode",
)

with tempfile.TemporaryDirectory(prefix="poi-slim-patch-") as temp:
    clone = Path(temp) / "app"
    shutil.copytree(app_dir, clone)
    target = clone / "tools" / "build_region.py"

    subprocess.run([sys.executable, str(patcher), "--app-dir", str(clone)], check=True)
    once = target.read_text(encoding="utf-8")
    assert once.count("def poi_search_fields(tags):") == 1
    assert once.count("poi.update(poi_search_fields(tags))") == 2
    assert '"tags":tags' not in once
    assert "self.pois.append(poi)" in once

    subprocess.run([sys.executable, str(patcher), "--app-dir", str(clone)], check=True)
    twice = target.read_text(encoding="utf-8")
    assert once == twice, "patcher is not idempotent"
    subprocess.run([sys.executable, "-m", "py_compile", str(target)], check=True)

    # Execute only the inserted pure helper (no osmium/shapely import needed).
    start = twice.index("POI_SEARCH_TAG_KEYS = (")
    end = twice.index("class Collector(osmium.SimpleHandler):", start)
    namespace = {}
    exec(compile(twice[start:end], "poi_search_fields_fixture", "exec"), namespace)

    tags = {key: f"value-{index}" for index, key in enumerate(expected_keys)}
    tags.update({"name": "千葉駅", "amenity": "station", "source": "survey"})
    fields = namespace["poi_search_fields"](tags)
    assert tuple(namespace["POI_SEARCH_TAG_KEYS"]) == expected_keys
    assert fields == {key: tags[key] for key in expected_keys}
    assert "name" not in fields, "primary name is retained separately on the POI record"
    assert "amenity" not in fields and "source" not in fields

print("PASS: node/way serializers omit tags, all 20 search fields are retained, noise is dropped, patch is idempotent")
