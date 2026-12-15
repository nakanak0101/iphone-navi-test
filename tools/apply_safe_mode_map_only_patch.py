#!/usr/bin/env python3
"""Keep the map available in graph Safe Mode without loading routing data."""
from __future__ import annotations
import argparse
from pathlib import Path
import sys

MAP_ONLY_LABEL = "地図のみ表示中 · 経路データ Safe Mode"
LEGACY_BROKEN_LABEL = '    $("mapLegend").textContent = "オフライン地図のみ ‼ number ペ刖のリーーリした ‼ 経路データ Safe Mode";'


def patch_app(source: str) -> str:
    marker = "async function loadOfflineMapOnly(region)"
    if marker in source:
        # Repair an already-patched candidate as well as generating clean output
        # from the original V1.6.1 source archive.
        if LEGACY_BROKEN_LABEL in source:
            if source.count(LEGACY_BROKEN_LABEL) != 1:
                raise ValueError("Expected exactly one legacy malformed Safe Mode map label")
            source = source.replace(
                LEGACY_BROKEN_LABEL,
                f'    $("mapLegend").textContent = "{MAP_ONLY_LABEL}";',
                1,
            )
        required = (
            'mode: "json"',
            "startedAt,",
            'const notice = $("graphBootSafeNotice");',
            'mapInfo = await NaviMapLibre.init(region, tileBlob);',
            '$("mapLibre").hidden = true;',
            'throw error;',
            'loadOfflineMapOnly(priorGraphBootAttempt.region || "chiba")',
            f'$("mapLegend").textContent = "{MAP_ONLY_LABEL}";',
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("Map-only Safe Mode patch is incomplete: " + ", ".join(missing))
        if "‼ number" in source:
            raise ValueError("Malformed legacy Safe Mode label remains")
        return source

    marker_old = '''    graphBootAttempt = {
      schemaVersion: 1,
      region,
      buildId: document.documentElement?.dataset?.buildId || "unknown",
      phase: "fetch",
      attemptedAt: Date.now()
    };'''
    marker_new = '''    const startedAt = Date.now();
    graphBootAttempt = {
      schemaVersion: 1,
      region,
      mode: "json",
      buildId: document.documentElement?.dataset?.buildId || "unknown",
      phase: "fetch",
      startedAt,
      attemptedAt: startedAt
    };'''
    if source.count(marker_old) != 1:
        raise ValueError("Expected exactly one graph boot marker initializer")
    patched = source.replace(marker_old, marker_new, 1)

    clear_old = '''    const retry = $("retryGraphBoot");
    if (retry) retry.hidden = true;
    $("routeBtn").disabled = false;'''
    clear_new = '''    const retry = $("retryGraphBoot");
    if (retry) retry.hidden = true;
    const notice = $("graphBootSafeNotice");
    if (notice) notice.hidden = true;
    $("routeBtn").disabled = false;'''
    if patched.count(clear_old) != 1:
        raise ValueError("Expected exactly one Safe Mode clear UI block")
    patched = patched.replace(clear_old, clear_new, 1)

    show_old = '''    $("retryGraphBoot").hidden = false;
    $("turnInstruction").textContent = "道路データ Safe Mode";
    status(message);'''
    show_new = '''    const notice = $("graphBootSafeNotice");
    if (notice) notice.hidden = false;
    const messageNode = $("graphBootSafeMessage");
    if (messageNode) messageNode.textContent = message;
    $("retryGraphBoot").hidden = false;
    $("turnInstruction").textContent = "道路データ Safe Mode";
    status(message);'''
    if patched.count(show_old) != 1:
        raise ValueError("Expected exactly one Safe Mode display block")
    patched = patched.replace(show_old, show_new, 1)

    helper_anchor = '  async function decodePackageJSON(blob){'
    helper = f'''  async function loadOfflineMapOnly(region){{
    // This recovery path reads only the locally stored PMTiles asset.
    // It deliberately does not call loadOfflineRegion() or request the routing graph.
    const tileBlob = await NaviDataManager.getAsset(region, region);
    if (!tileBlob) throw new Error("保存済みのオフライン地図が見つかりません");
    if (!NaviMapLibre.available()) throw new Error("オフライン地図ライブラリを利用できません");
    $("mapLibre").hidden = false;
    $("mapCanvas").style.visibility = "visible";
    let mapInfo;
    try {{
      mapInfo = await NaviMapLibre.init(region, tileBlob);
    }} catch (error) {{
      $("mapLibre").hidden = true;
      $("mapCanvas").style.visibility = "visible";
      throw error;
    }}
    NaviMapLibre.setViewMode(viewMode);
    NaviMapLibre.setFollowHeading(followHeading);
    NaviMapLibre.setBuildingsEnabled(building3d);
    $("mapCanvas").style.visibility = "hidden";
    $("mapLegend").textContent = "{MAP_ONLY_LABEL}";
    if (!mapInfo.buildingsAvailable) status("地図のみ表示中 · 3D建物レイヤーは利用できません。道路データは再試行まで読み込みません");
    else status("地図のみ表示中 · 道路データは再試行まで読み込みません");
    return true;
  }}
'''
    if patched.count(helper_anchor) != 1:
        raise ValueError("Expected exactly one decodePackageJSON helper anchor")
    patched = patched.replace(helper_anchor, helper + helper_anchor, 1)

    safe_old = '''  if (priorGraphBootAttempt) {
    showGraphBootSafeMode("前回の道路データ読み込みが完了していません（" + priorGraphBootAttempt.phase + "）。自動再試行を停止しました。設定から手動で再試行できます");
  } else {'''
    safe_new = '''  if (priorGraphBootAttempt) {
    showGraphBootSafeMode("前回の道路データ読み込みが完了していません（" + priorGraphBootAttempt.phase + "）。地図のみで起動しました。再試行を押すまで道路データは読み込みません");
    loadOfflineMapOnly(priorGraphBootAttempt.region || "chiba").catch(error => {
      console.warn("Safe Mode map-only restore failed", error);
      status("道路データ Safe Mode · 地図データを表示できません: " + error.message);
    });
  } else {'''
    if patched.count(safe_old) != 1:
        raise ValueError("Expected exactly one previous-attempt startup branch")
    patched = patched.replace(safe_old, safe_new, 1)
    return patched


def patch_index(source: str) -> str:
    if 'id="graphBootSafeNotice"' in source and 'id="retryGraphBoot"' in source:
        return source
    old_button = '      <button id="retryGraphBoot" class="primary" type="button" hidden>保存済み道路データを手動で再読み込み</button>\n'
    if source.count(old_button) != 1:
        raise ValueError("Expected exactly one Safe Mode retry button from the Safe Mode patch")
    source = source.replace(old_button, "", 1)
    status_anchor = '      <div class="status-line" id="statusLine">GPS未開始 · デモ道路網を使用中</div>'
    notice = status_anchor + '''\n      <section class="data-manager" id="graphBootSafeNotice" hidden>
        <p class="note" id="graphBootSafeMessage" role="status">前回の道路データ読み込みが完了していません。地図のみ表示しています。</p>
        <button id="retryGraphBoot" class="primary" type="button" hidden>道路データを再試行</button>
      </section>'''
    if source.count(status_anchor) != 1:
        raise ValueError("Expected exactly one main status anchor")
    return source.replace(status_anchor, notice, 1)


def patch_app_dir(app_dir: Path) -> bool:
    app_path, index_path = app_dir / "js" / "app.js", app_dir / "index.html"
    if not app_path.is_file() or not index_path.is_file():
        raise FileNotFoundError("Expected js/app.js and index.html")
    old_app, old_index = app_path.read_text(encoding="utf-8"), index_path.read_text(encoding="utf-8")
    new_app, new_index = patch_app(old_app), patch_index(old_index)
    if new_app != old_app: app_path.write_text(new_app, encoding="utf-8", newline="\n")
    if new_index != old_index: index_path.write_text(new_index, encoding="utf-8", newline="\n")
    return new_app != old_app or new_index != old_index


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    changed = patch_app_dir(args.app_dir)
    print("Map-only Safe Mode patch " + ("applied" if changed else "already applied"))
    return 0

if __name__ == "__main__":
    try: raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
