#!/usr/bin/env python3
from __future__ import annotations
import importlib.util
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATCHER = ROOT / "tools" / "apply_maplibre_memory_release_experiment.py"
spec = importlib.util.spec_from_file_location("e7_patcher", PATCHER)
module = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(module)

def main() -> None:
    app_dir = Path(__import__("sys").argv[1]) if len(__import__("sys").argv) > 1 else None
    if app_dir is None:
        raise SystemExit("Usage: python tests/test_maplibre_memory_release_experiment.py <candidate-app-dir>")
    with tempfile.TemporaryDirectory() as temp:
        fixture = Path(temp)
        (fixture / "js").mkdir()
        for name in ("app.js", "maplibre-adapter.js"):
            shutil.copy2(app_dir / "js" / name, fixture / "js" / name)
        module.apply(fixture)
        first = {name: (fixture / "js" / name).read_bytes() for name in ("app.js", "maplibre-adapter.js")}
        module.apply(fixture)
        second = {name: (fixture / "js" / name).read_bytes() for name in first}
        assert first == second, "E7 patcher must be byte-idempotent"

        app = (fixture / "js" / "app.js").read_text(encoding="utf-8")
        adapter = (fixture / "js" / "maplibre-adapter.js").read_text(encoding="utf-8")
        release_call = app.index("const releaseResult = await NaviMapLibre.releaseForMemoryTest()")
        region_load = app.index('await loadOfflineRegion("chiba");', release_call)
        assert release_call < region_load, "MapLibre must be released before decompression begins"
        assert 'new URLSearchParams(window.location.search).get("naviDecompressMapRelease") === "1"' in app
        assert 'mode: MAP_RELEASE_EXPERIMENT_ENABLED ? "map-released" : "map-active"' in app
        assert 'outcome: "success"' in app and 'outcome: "failed"' in app
        assert "decompressStartedAt" in app and "decompressCompletedAt" in app
        assert "async function releaseForMemoryTest()" in adapter
        assert adapter.index('window.maplibregl.removeProtocol("pmtiles")') < adapter.index("protocol = null;")
        assert "releaseForMemoryTest, isReady" in adapter

        bad = "/* drifted */"
        try:
            module.patch_adapter(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("adapter patcher must fail closed on an unknown source")

    print("PASS: E7 patch is opt-in by query parameter, releases MapLibre before loadOfflineRegion, records bounded phase/result data, is idempotent and fails closed")

if __name__ == "__main__":
    main()
