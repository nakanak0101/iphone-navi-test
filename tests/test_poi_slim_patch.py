#!/usr/bin/env python3
"""Test the POI slimming patcher against the extracted V1.6.1 builder."""
from __future__ import annotations
import shutil, subprocess, sys, tempfile
from pathlib import Path

patcher=Path(sys.argv[1]).resolve()
app_dir=Path(sys.argv[2]).resolve()
with tempfile.TemporaryDirectory(prefix="poi-slim-patch-") as temp:
    clone=Path(temp)/"app"
    shutil.copytree(app_dir,clone)
    target=clone/"tools/build_region.py"
    subprocess.run([sys.executable,str(patcher),"--app-dir",str(clone)],check=True)
    once=target.read_text(encoding="utf-8")
    assert once.count("def poi_search_fields(tags):")==1
    assert once.count("poi.update(poi_search_fields(tags))")==2
    assert '"tags":tags' not in once
    assert 'self.pois.append(poi)' in once
    subprocess.run([sys.executable,str(patcher),"--app-dir",str(clone)],check=True)
    twice=target.read_text(encoding="utf-8")
    assert once==twice,"patcher is not idempotent"
    subprocess.run([sys.executable,"-m","py_compile",str(target)],check=True)

    # Execute only the inserted pure helper (no osmium/shapely import needed).
    start=twice.index("POI_SEARCH_TAG_KEYS = (")
    end=twice.index("class Collector(osmium.SimpleHandler):",start)
    namespace={}
    exec(compile(twice[start:end],"poi_search_fields_fixture","exec"),namespace)
    tags={
        "name":"千葉駅","category":"railway","brand":"Test Brand",
        "name:ja-Hira":"ちばえき","addr:city":"千葉市",
        "addr:postcode":"260-0026","amenity":"station","source":"survey",
    }
    fields=namespace["poi_search_fields"](tags)
    assert fields=={"brand":"Test Brand","name:ja-Hira":"ちばえき","addr:city":"千葉市","addr:postcode":"260-0026"}
    assert "amenity" not in fields and "source" not in fields

print("PASS: POI node/way serialization is slim, helper preserves search fields, patch is idempotent, builder compiles")
