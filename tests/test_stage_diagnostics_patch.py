#!/usr/bin/env python3
from __future__ import annotations
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_stage_diagnostics_patch import patch_app_dir  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("app_dir", type=Path)
    app_dir = parser.parse_args().app_dir
    core_paths = [app_dir / "js" / name for name in ("osm-graph.js", "router.js", "navigation.js")]
    core_before = {path: path.read_bytes() for path in core_paths}
    patch_app_dir(app_dir)  # accept either first application or an already-patched app
    assert all(path.read_bytes() == core_before[path] for path in core_paths), "diagnostics must not edit core graph/router/navigation sources"
    app = (app_dir / "js" / "app.js").read_text(encoding="utf-8")
    html = (app_dir / "index.html").read_text(encoding="utf-8")
    diag = (app_dir / "js" / "stage-diagnostics.js").read_text(encoding="utf-8")
    for stage in [
        '"routing.asset_lookup"', '"routing.decompress_text"', '"routing.json_parse"',
        '"poi.decompress_text"', '"poi.json_parse"', '"addresses.decompress_text"',
        '"addresses.json_parse"', '"route.start_nearest_segments"',
        '"route.destination_nearest_segments"', '"gps.nearest_segments"'
    ]:
        assert stage in app, f"missing timed stage {stage}"
    for stage in [
        '"routing.graph_convert"', '"search.first_call_index_plus_query"',
        '"search.cached_query"', '"routing.find_path"'
    ]:
        assert stage in diag, f"missing wrapped stage {stage}"
    assert "performance.now" in diag
    assert "assetBlobBytes" in diag and "inputBytes" not in diag
    assert "performance.memory" in diag
    assert "WebKit" in html and "GPS" in html and "検索語" in html
    assert 'fetch("./data/build-info.json"' in diag
    assert "const stageDiagnostics = window.NaviDiagnostics" in app, "missing fail-open no-op fallback if diagnostics JS fails to load"
    assert 'window.NaviDiagnostics.measureAsync("routing.' not in app and 'window.NaviDiagnostics.measure("routing.' not in app, "app instrumentation calls must use the fail-open alias"
    assert "sendBeacon" not in diag and "localStorage" not in diag and "indexedDB" not in diag
    assert html.index('js/stage-diagnostics.js') < html.index('js/app.js')
    for forbidden in ["destination", "coords", "heading", "routePath", "edgeId"]:
        assert f'item.{forbidden}' not in diag
    assert patch_app_dir(app_dir) is False, "second patch must be idempotent"
    print("PASS: privacy-safe stage diagnostics patch is idempotent and avoids editing graph/router/navigation sources")

if __name__ == "__main__":
    main()
