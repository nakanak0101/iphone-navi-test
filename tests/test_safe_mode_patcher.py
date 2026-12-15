#!/usr/bin/env python3
from __future__ import annotations

import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_safe_mode_patch import patch_app_dir  # noqa: E402


def main() -> None:
    archive = ROOT / "iphone_navi_v1_6.zip"
    if not archive.is_file():
        raise FileNotFoundError(archive)

    with tempfile.TemporaryDirectory(prefix="navi-safe-mode-test-") as temp:
        target = Path(temp)
        with zipfile.ZipFile(archive) as package:
            package.extractall(target)
        app_dir = target / "iphone_navi_v1_6"
        assert (app_dir / "VERSION.txt").read_text().strip() == "1.6.1"

        changed = patch_app_dir(app_dir)
        assert changed, "first patch must modify the baseline"
        app = (app_dir / "js" / "app.js").read_text(encoding="utf-8")
        html = (app_dir / "index.html").read_text(encoding="utf-8")

        assert app.count('const GRAPH_BOOT_MARKER_KEY = "iphone-navi:graph-boot:v1";') == 1
        assert "graph=NaviOSMGraph.toGraph(raw);" in app
        assert "consume:true" not in app, "Step 1 must use the default JSON graph conversion path"
        assert "raw=null;" in app
        load_start = app.index("async function loadOfflineRegion(region)")
        load_end = app.index("async function loadOfflineMapOnly(region)", load_start)
        load_section = app[load_start:load_end]
        raw_release = load_section.index("raw=null;")
        post_release = load_section[raw_release:]
        assert "graph.metadata?.restrictionRelationsFound" in post_release
        assert "graph.metadata?.turnRestrictionsCompiled" in post_release
        assert "graph.metadata?.turnRestrictionsUnsupported" in post_release
        assert "graph.metadata?.turnRestrictionsOutsideGraph" in post_release
        assert "raw.metadata" not in post_release, "released raw JSON must not be accessed afterward"
        assert 'setGraphBootPhase("decompress")' in app
        assert 'setGraphBootPhase("parse")' in app
        assert 'setGraphBootPhase("convert")' in app
        assert 'setGraphBootPhase("poi")' in app
        assert 'setGraphBootPhase("addresses")' in app
        assert 'setGraphBootPhase("tiles")' in app
        assert 'if (graphBootSafeMode) { status("道路データはSafe Mode中です。設定から手動で再試行してください"); return; }' in app
        assert 'const priorGraphBootAttempt = readGraphBootAttempt();' in app
        assert 'await loadOfflineRegion("chiba");' in app
        assert 'showGraphBootSafeMode("保存データの読み込みに失敗しました。自動再試行を停止しました: " + error.message);' in app
        boot_section = app[app.index("const priorGraphBootAttempt ="):]
        marker_start = boot_section.index("if (priorGraphBootAttempt)")
        restore_start = boot_section.index("} else {", marker_start)
        safe_branch = boot_section[marker_start:restore_start]
        assert "showGraphBootSafeMode(" in safe_branch
        restore_branch = boot_section[restore_start:]
        catch_start = restore_branch.index("}catch(error){")
        assert "routeTo(" + chr(34) + "千葉駅" + chr(34) + ");" not in restore_branch[catch_start:]
        assert "showGraphBootSafeMode(" in restore_branch[catch_start:]
        assert html.count('id="retryGraphBoot"') == 1

        second = patch_app_dir(app_dir)
        assert not second, "patch must be idempotent"
        print("PASS: Safe Mode patch applies to the real V1.6.1 archive, fails closed, and is idempotent")


if __name__ == "__main__":
    main()
