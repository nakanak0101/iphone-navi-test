#!/usr/bin/env python3
"""Fix only the two verified Safe Mode user-facing strings in js/app.js."""
from __future__ import annotations
import argparse, os, stat, tempfile
from pathlib import Path

OLD_LEGEND = '"オフライン地図のみ ‼ number ペ刖のリーーリした ‼ 経路データ Safe Mode"'
NEW_LEGEND = '"オフライン地図のみ · 道路データは未読込（Safe Mode）"'
OLD_CSR = (
    '"回続いています。設定から保存済み道路データを削除して再ダウンロードしてください。" +\n'
    '      " CSR方式は実験フラグがONの場合だけ試せます（既定OFF）。";'
)
NEW_CSR = '"回続いています。設定から保存済み道路データを削除して再ダウンロードしてください。";'

def replace_exact(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count == 1:
        return source.replace(old, new, 1)
    if count == 0 and new in source:
        return source
    raise ValueError(f"{label}: expected one known source string or its fixed form; found {count} old matches")

def patch_source(source: str) -> str:
    updated = replace_exact(source, OLD_LEGEND, NEW_LEGEND, "Safe Mode legend")
    updated = replace_exact(updated, OLD_CSR, NEW_CSR, "CSR hint")
    if "‼" in updated or "ペ刖" in updated or "リーーリ" in updated:
        raise ValueError("Known corrupted Japanese UI fragments remain")
    if "CSR方式は実験フラグがONの場合だけ試せます" in updated:
        raise ValueError("Nonexistent CSR runtime hint remains")
    return updated

def write_atomic(path: Path, content: str) -> None:
    mode = stat.S_IMODE(path.stat().st_mode)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except Exception:
        try: os.unlink(temporary)
        except OSError: pass
        raise

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", type=Path, required=True)
    args = parser.parse_args()
    target = args.app_dir / "js" / "app.js"
    if not target.is_file(): raise SystemExit(f"Missing application source: {target}")
    original = target.read_text(encoding="utf-8")
    try: updated = patch_source(original)
    except ValueError as error: raise SystemExit(str(error)) from error
    if updated != original:
        write_atomic(target, updated)
        print("Fixed Safe Mode legend and removed nonexistent CSR runtime hint")
    else:
        print("Safe Mode UI strings already fixed")

if __name__ == "__main__":
    main()
