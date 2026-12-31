#!/usr/bin/env python3
"""Show safe numeric decompression checkpoint metadata after an interrupted graph load."""
from __future__ import annotations
import argparse
import os
import stat
import tempfile
from pathlib import Path

OLD_ANCHOR = '''  let priorGraphBootAttempt = readGraphBootAttempt();
  if (priorGraphBootAttempt?.interruptedByUser === true) {'''

NEW_ANCHOR = '''  function formatDecompressCheckpointSummary(marker) {
    const record = marker && marker.decompressExperiment;
    if (!record || !["E1", "E2", "E3", "E4", "E5", "E6"].includes(record.mode) ||
        !Number.isSafeInteger(record.expandedBytes) || record.expandedBytes < 0 ||
        typeof record.buildId !== "string" || !/^[a-f0-9]{1,16}$/i.test(record.buildId)) return "";
    const mib = (record.expandedBytes / (1024 * 1024)).toFixed(1);
    const state = record.complete === true ? "完了" : "中断時の最終記録";
    let e6 = "";
    if (record.mode === "E6") {
      const nodes = Number.isSafeInteger(record.nodeCount) ? record.nodeCount : null;
      const edges = Number.isSafeInteger(record.edgeCount) ? record.edgeCount : null;
      const elapsed = Number.isSafeInteger(record.elapsedThroughHeartbeatMs) && record.elapsedThroughHeartbeatMs >= 0
        ? (record.elapsedThroughHeartbeatMs / 1000).toFixed(1) + "s" : "unknown";
      e6 = " · nodes=" + (nodes === null ? "unknown" : nodes) +
        " · edges=" + (edges === null ? "unknown" : edges) + " · time-through-heartbeat=" + elapsed;
    }
    return " 前回の展開実験: " + record.mode + " · " + mib +
      " MiB · " + state + e6 + " · BUILD_ID " + record.buildId;
  }

  let priorGraphBootAttempt = readGraphBootAttempt();
  if (priorGraphBootAttempt?.interruptedByUser === true) {'''

OLD_SHOW_PRIOR = '''    recordGraphBootFailure(priorGraphBootAttempt);
    showGraphBootSafeMode("前回の道路データ読み込みが完了していません（" + priorGraphBootAttempt.phase + "）。地図のみで起動しました。再試行を押すまで道路データは読み込みません");'''

NEW_SHOW_PRIOR = '''    recordGraphBootFailure(priorGraphBootAttempt);
    const checkpointSummary = formatDecompressCheckpointSummary(priorGraphBootAttempt);
    showGraphBootSafeMode("前回の道路データ読み込みが完了していません（" + priorGraphBootAttempt.phase + "）。地図のみで起動しました。再試行を押すまで道路データは読み込みません" + checkpointSummary);'''

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count=source.count(old)
    if count!=1:
        raise ValueError(f"{label}: expected one exact anchor, found {count}")
    return source.replace(old,new,1)

def patch_app(source: str) -> str:
    if "function formatDecompressCheckpointSummary(marker)" in source:
        if "const checkpointSummary = formatDecompressCheckpointSummary(priorGraphBootAttempt);" not in source:
            raise ValueError("decompression checkpoint formatter is only partially integrated")
        old_modes = '["E1", "E2", "E3", "E4", "E5"]'
        new_modes = '["E1", "E2", "E3", "E4", "E5", "E6"]'
        if old_modes in source:
            if source.count(old_modes) != 1:
                raise ValueError("decompression checkpoint mode allow-list is ambiguous")
            source = source.replace(old_modes, new_modes, 1)
        required = (new_modes, 'record.mode === "E6"', "record.elapsedThroughHeartbeatMs",
                    "record.nodeCount", "record.edgeCount")
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("E6 checkpoint summary integration is incomplete: " + ", ".join(missing))
        return source
    source=replace_once(source,OLD_ANCHOR,NEW_ANCHOR,"insert decompression checkpoint summary")
    source=replace_once(source,OLD_SHOW_PRIOR,NEW_SHOW_PRIOR,"include checkpoint summary in Safe Mode")
    required=[
        '["E1", "E2", "E3", "E4", "E5", "E6"]',
        "Number.isSafeInteger(record.expandedBytes)",
        "record.buildId",
        "record.complete === true",
        "const checkpointSummary = formatDecompressCheckpointSummary(priorGraphBootAttempt);"
    ]
    missing=[item for item in required if item not in source]
    if missing: raise ValueError("checkpoint summary patch incomplete: "+", ".join(missing))
    return source

def write_atomic(path: Path, content: str) -> None:
    mode=stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd,temp=tempfile.mkstemp(prefix=path.name+".",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="") as stream: stream.write(content)
        os.chmod(temp,mode);os.replace(temp,path)
    except Exception:
        try:os.unlink(temp)
        except OSError:pass
        raise

def patch_dir(root: Path) -> bool:
    path=root/"js/app.js"
    if not path.is_file():raise FileNotFoundError(str(path))
    before=path.read_text(encoding="utf-8")
    after=patch_app(before)
    if before==after:return False
    write_atomic(path,after)
    return True

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir",required=True,type=Path)
    args=parser.parse_args()
    changed=patch_dir(args.app_dir)
    print("Decompress checkpoint summary patch "+("applied" if changed else "already applied"))

if __name__=="__main__":main()
