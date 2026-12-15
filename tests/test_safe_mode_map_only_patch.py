#!/usr/bin/env python3
from __future__ import annotations
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_safe_mode_map_only_patch import patch_app, patch_app_dir  # noqa: E402

MAP_ONLY_LABEL = '地図のみ表示中 · 経路データ Safe Mode'
BROKEN_LABEL = '    $("mapLegend").textContent = "オフライン地図のみ ‼ number ペ刖のリーーリした ‼ 経路データ Safe Mode";'


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("app_dir", type=Path)
    app_dir = parser.parse_args().app_dir
    core_paths = [app_dir / "js" / name for name in ("osm-graph.js", "router.js", "navigation.js")]
    core_before = {path: path.read_bytes() for path in core_paths}
    patch_app_dir(app_dir)  # accept either first application or an already-patched app
    assert all(path.read_bytes() == core_before[path] for path in core_paths), "map-only Safe Mode must not edit graph/router/navigation sources"
    app = (app_dir / "js" / "app.js").read_text(encoding="utf-8")
    html = (app_dir / "index.html").read_text(encoding="utf-8")
    helper = app[app.index("async function loadOfflineMapOnly(region)"):app.index("async function decodePackageJSON(blob)")]
    assert 'mode: "json"' in app and "startedAt," in app
    assert 'NaviDataManager.getAsset(region, region)' in helper
    assert 'NaviMapLibre.init(region, tileBlob)' in helper
    assert '$("mapLibre").hidden = true;' in helper
    assert "throw error;" in helper
    assert 'getAsset(region,region+"-routing")' not in helper
    assert f'$("mapLegend").textContent = "{MAP_ONLY_LABEL}";' in helper
    assert "‼ number" not in helper, "Safe Mode map label must not contain malformed text"
    safe_start = app.index("if (priorGraphBootAttempt)")
    safe_end = app.index("} else {", safe_start)
    safe_branch = app[safe_start:safe_end]
    assert 'loadOfflineMapOnly(priorGraphBootAttempt.region || "chiba")' in safe_branch
    assert "loadOfflineRegion(" not in safe_branch, "interrupted boot must not trigger automatic routing reload"
    assert html.count('id="graphBootSafeNotice"') == 1
    assert html.count('id="retryGraphBoot"') == 1
    assert html.index('id="graphBootSafeNotice"') < html.index('id="settingsDialog"'), "retry notice must be visible outside the closed settings dialog"

    # A previously patched app with the old malformed label is upgraded in place.
    legacy = app.replace(f'$("mapLegend").textContent = "{MAP_ONLY_LABEL}";', BROKEN_LABEL.strip(), 1)
    repaired = patch_app(legacy)
    assert f'$("mapLegend").textContent = "{MAP_ONLY_LABEL}";' in repaired
    assert "‼ number" not in repaired

    assert patch_app_dir(app_dir) is False, "second patch must be idempotent"
    print("PASS: map-only Safe Mode restores PMTiles, keeps routing explicit, and uses readable status text")

if __name__ == "__main__":
    main()
