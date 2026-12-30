#!/usr/bin/env python3
"""Apply a CSS/HTML-only map-first layout improvement without changing app behavior."""
from __future__ import annotations

import argparse
import os
import stat
import tempfile
from pathlib import Path

CSS_MARKER = "/* MAP-FIRST MOBILE VIEWPORT: 2026-12-30 */"
CSS_APPEND = r"""

/* MAP-FIRST MOBILE VIEWPORT: 2026-12-30 */
/* Keep every navigation control available while giving the map more vertical room. */
#app { min-height: 0; }
main { min-height: 0; overflow: hidden; }
.map-wrap {
  flex: 1 1 0%;
  min-height: max(42dvh, 280px);
}
.bottom-panel {
  flex: 0 1 auto;
  min-height: 0;
  max-height: min(36dvh, 300px);
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  padding: 8px 10px;
}
.metrics {
  gap: 6px;
  margin-bottom: 8px;
}
.metrics div { padding: 5px 3px; }
.metrics strong { font-size: clamp(18px, 4.8vw, 21px); }
.search-row { gap: 6px; }
.search-row input {
  min-height: 40px;
  padding: 9px 10px;
}
.search-row button { min-height: 40px; padding: 8px 12px; }
.action-row { gap: 6px; margin-top: 6px; }
.action-row button {
  min-height: 36px;
  padding: 7px 4px;
}
.status-line { margin-top: 6px; min-height: 14px; }
.safe-mode-notice {
  margin: 6px 0 0;
  padding: 0;
}
.safe-mode-details {
  color: #cbd5dc;
  font-size: 11px;
}
.safe-mode-details summary {
  cursor: pointer;
  min-height: 32px;
  display: flex;
  align-items: center;
  padding: 6px 9px;
  border: 1px solid #405362;
  border-radius: 9px;
  background: #1d2d39;
  color: #dce6ed;
  list-style: revert;
}
.safe-mode-details[open] summary { margin-bottom: 4px; }
.safe-mode-details #graphBootSafeMessage {
  margin: 5px 2px 7px;
  line-height: 1.45;
}
.safe-mode-notice > #retryGraphBoot {
  width: 100%;
  min-height: 38px;
  margin-top: 5px;
}
@media (max-height: 520px) {
  .map-wrap { min-height: max(34dvh, 150px); }
  .bottom-panel {
    max-height: min(44dvh, 210px);
    padding: 6px 9px;
  }
  .metrics { margin-bottom: 5px; }
  .metrics div { padding: 3px 2px; }
  .search-row input, .search-row button { min-height: 36px; }
  .action-row button { min-height: 32px; padding: 5px 3px; }
}
@media (min-width: 700px) {
  .bottom-panel { max-height: 34dvh; }
  .safe-mode-notice { max-width: 720px; }
}
"""

HTML_OLD = '''      <section class="data-manager" id="graphBootSafeNotice" hidden>
        <p class="note" id="graphBootSafeMessage" role="status">前回の道路データ読み込みが完了していません。地図のみ表示しています。</p>
        <button id="retryGraphBoot" class="primary" type="button" hidden>道路データを再試行</button>
      </section>'''
HTML_NEW = '''      <section class="data-manager safe-mode-notice" id="graphBootSafeNotice" hidden>
        <details class="safe-mode-details">
          <summary>道路データ Safe Mode · 詳細</summary>
          <p class="note" id="graphBootSafeMessage" role="status">前回の道路データ読み込みが完了していません。地図のみ表示しています。</p>
        </details>
        <button id="retryGraphBoot" class="primary" type="button" hidden>道路データを再試行</button>
      </section>'''

REQUIRED_IDS = {
    "mapCanvas", "mapLibre", "turnCard", "turnIcon", "turnDistance",
    "turnInstruction", "locateBtn", "zoomIn", "zoomOut", "view2dBtn",
    "view3dBtn", "headingBtn", "mapLegend", "speed", "remaining", "eta",
    "destinationInput", "routeBtn", "demoBtn", "stopBtn", "voiceBtn",
    "statusLine", "graphBootSafeNotice", "graphBootSafeMessage",
    "retryGraphBoot", "settingsBtn", "settingsDialog", "closeSettings",
}

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise ValueError(f"{label}: expected exactly one source anchor, found {count}")
    return source.replace(old, new, 1)

def element_ids(html: str) -> set[str]:
    import re
    return set(re.findall(r'\bid\s*=\s*"([^"]+)"', html))

def patch_css(source: str) -> str:
    if CSS_MARKER in source:
        required = (
            "min-height: max(42dvh, 280px)",
            "max-height: min(36dvh, 300px)",
            "overflow-y: auto",
            "overscroll-behavior: contain",
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("existing map-first CSS patch is incomplete: " + ", ".join(missing))
        return source
    return source.rstrip() + "\n" + CSS_APPEND.lstrip()

def patch_html(source: str) -> str:
    if 'class="safe-mode-details"' in source:
        if 'id="graphBootSafeMessage"' not in source or 'id="retryGraphBoot"' not in source:
            raise ValueError("Safe Mode details wrapper exists but required controls are missing")
        return source
    before_ids = element_ids(source)
    source = replace_once(source, HTML_OLD, HTML_NEW, "wrap Safe Mode detail message")
    after_ids = element_ids(source)
    if before_ids != after_ids:
        raise ValueError("HTML element IDs changed during layout patch")
    missing = REQUIRED_IDS - after_ids
    if missing:
        raise ValueError("required navigation controls missing: " + ", ".join(sorted(missing)))
    return source

def write_atomic(path: Path, content: str) -> None:
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd, temp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
        os.chmod(temp, mode)
        os.replace(temp, path)
    except Exception:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise

def patch_dir(root: Path) -> bool:
    targets = {
        root / "css/navi.css": patch_css,
        root / "index.html": patch_html,
    }
    staged: dict[Path, tuple[str, str]] = {}
    for path, transform in targets.items():
        if not path.is_file():
            raise FileNotFoundError("required layout file missing: " + str(path))
        before = path.read_text(encoding="utf-8")
        staged[path] = (before, transform(before))
    changed = any(before != after for before, after in staged.values())
    for path, (before, after) in staged.items():
        if before != after:
            write_atomic(path, after)
    return changed

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    changed = patch_dir(args.app_dir)
    print("Map-first viewport patch " + ("applied" if changed else "already applied"))
    print("Runtime JavaScript files are intentionally unchanged.")

if __name__ == "__main__":
    main()
