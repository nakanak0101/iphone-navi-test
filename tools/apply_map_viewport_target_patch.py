#!/usr/bin/env python3
"""Give the iPhone portrait map the extra vertical room marked in the 2026-12-31 device screenshot."""
from __future__ import annotations

import argparse
import os
import stat
import tempfile
from pathlib import Path

MARKER = "/* MAP-VIEWPORT-TARGET: 2026-12-31 */"
CSS_APPEND = r"""

/* MAP-VIEWPORT-TARGET: 2026-12-31 */
/* Match the user's portrait iPhone target while keeping the existing controls reachable. */
@media (max-width: 699px) and (min-height: 521px) {
  .map-wrap {
    flex: 1 1 0%;
    min-height: max(58dvh, 400px);
  }
  .bottom-panel {
    flex: 0 1 auto;
    min-height: 0;
    max-height: min(22dvh, 185px);
    overflow-y: auto;
    overscroll-behavior: contain;
    padding: 6px 10px;
  }
  .metrics {
    gap: 5px;
    margin-bottom: 6px;
  }
  .metrics div { padding: 4px 2px; }
  .metrics strong { font-size: clamp(18px, 4.8vw, 21px); }
  .search-row { gap: 6px; }
  .search-row input {
    min-height: 36px;
    padding: 7px 9px;
  }
  .search-row button {
    min-height: 36px;
    padding: 7px 10px;
  }
  .action-row {
    gap: 6px;
    margin-top: 5px;
  }
  .action-row button {
    min-height: 32px;
    padding: 5px 4px;
  }
  .status-line {
    margin-top: 5px;
    min-height: 12px;
  }
}
"""

def patch_css(source: str) -> str:
    if MARKER in source:
        required = (
            "@media (max-width: 699px) and (min-height: 521px)",
            "min-height: max(58dvh, 400px)",
            "max-height: min(22dvh, 185px)",
            "overflow-y: auto",
            "overscroll-behavior: contain",
            "min-height: 36px",
            "min-height: 32px",
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("existing map viewport target patch is incomplete: " + ", ".join(missing))
        return source
    return source.rstrip() + "\n" + CSS_APPEND.lstrip()

def write_atomic(path: Path, content: str) -> None:
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise

def patch_dir(root: Path) -> bool:
    css_path = root / "css/navi.css"
    if not css_path.is_file():
        raise FileNotFoundError("required stylesheet missing: " + str(css_path))
    before = css_path.read_text(encoding="utf-8")
    after = patch_css(before)
    if before == after:
        return False
    write_atomic(css_path, after)
    return True

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    changed = patch_dir(args.app_dir)
    print("Map viewport target patch " + ("applied" if changed else "already applied"))
    print("Only css/navi.css is modified; HTML and runtime JavaScript are unchanged.")

if __name__ == "__main__":
    main()
