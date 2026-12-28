#!/usr/bin/env python3
"""Recover the production GPS watch state after permission and position errors."""
from __future__ import annotations
import argparse, os, stat, tempfile
from pathlib import Path

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise ValueError(f"{label}: expected one exact anchor, found {count}")
    return source.replace(old, new, 1)

ERROR_HELPER = """  function handleGpsWatchError(error) {
    recordGpsDiagnosticError(error);
    const code = Number(error && error.code);
    if (code === 1) {
      gpsPermissionDenied = true;
      gpsRecovering = false;
      NaviGPS.stop();
      watching = false;
      safeModeFirstGpsFixPending = false;
      gpsFilter.reset();
      progressMonitor = NaviNavigation.createProgressMonitor();
      updateGpsControls();
      status("位置情報が許可されていません");
      return;
    }
    gpsPermissionDenied = false;
    gpsRecovering = !!watching;
    updateGpsControls();
    if (code === 2) {
      status(watching ? "GPS位置を取得できません。測位を再試行しています" : "GPSを開始できませんでした");
    } else if (code === 3) {
      status(watching ? "GPS測位がタイムアウトしました。測位を再試行しています" : "GPSを開始できませんでした");
    } else {
      status(watching ? "GPS測位に問題があります。再取得を待っています" : "GPSを開始できませんでした");
    }
  }

"""

def patch_app(source: str) -> str:
    if "let safeModeFirstGpsFixPending = false, gpsPermissionDenied = false, gpsRecovering = false;" not in source:
        source = replace_once(source,
            "let safeModeFirstGpsFixPending = false, gpsPermissionDenied = false;",
            "let safeModeFirstGpsFixPending = false, gpsPermissionDenied = false, gpsRecovering = false;",
            "GPS error recovery state")

    old_status = '    if (gpsStatus) gpsStatus.textContent = watching ? "GPS測位中" : "GPS停止中";'
    new_status = '''    if (gpsStatus) gpsStatus.textContent = gpsPermissionDenied
      ? "GPS停止中 · 位置情報が許可されていません"
      : (watching ? (gpsRecovering ? "GPS再取得中" : "GPS測位中") : "GPS停止中");'''
    source = replace_once(source, old_status, new_status, "GPS watch status")

    if "function handleGpsWatchError(error)" not in source:
        source = replace_once(source, "  function startGpsWatch() {",
                              ERROR_HELPER + "  function startGpsWatch() {",
                              "insert GPS watch error handler")

    old_start_error = '''    watching = NaviGPS.start(handleGpsPosition, error => {
      recordGpsDiagnosticError(error);
      if (Number(error && error.code) === 1) {
        gpsPermissionDenied = true;
        status("位置情報が許可されていません");
      } else {
        status("GPSエラー: " + (error && error.message ? error.message : "測位に失敗しました"));
      }
    });'''
    new_start_error = '    watching = NaviGPS.start(handleGpsPosition, handleGpsWatchError);'
    source = replace_once(source, old_start_error, new_start_error, "use centralized watch error handler")

    source = replace_once(source,
        "    gpsPermissionDenied = false;\n    gpsFilter.reset();",
        "    gpsPermissionDenied = false;\n    gpsRecovering = false;\n    gpsFilter.reset();",
        "reset recovery state before GPS start")

    source = replace_once(source,
        "    safeModeFirstGpsFixPending = false;\n    gpsFilter.reset();",
        "    safeModeFirstGpsFixPending = false;\n    gpsRecovering = false;\n    gpsPermissionDenied = false;\n    gpsFilter.reset();",
        "reset recovery state on explicit GPS stop")

    source = replace_once(source,
        "    const filtered=gpsFilter.push(raw);\n    recordGpsDiagnostic(raw, filtered);",
        "    const filtered=gpsFilter.push(raw);\n    if (gpsRecovering) { gpsRecovering = false; updateGpsControls(); }\n    recordGpsDiagnostic(raw, filtered);",
        "clear recovery state when GPS resumes")

    old_permission_change = '''      if (permission && typeof permission.addEventListener === "function")
        permission.addEventListener("change", () => {
          gpsDiagnosticState.permission = ["granted", "prompt", "denied"].includes(permission.state)
            ? permission.state : "prompt";
          publishGpsProbeState();
        });'''
    new_permission_change = '''      if (value === "denied" && watching) handleGpsWatchError({ code: 1 });
      if (permission && typeof permission.addEventListener === "function")
        permission.addEventListener("change", () => {
          gpsDiagnosticState.permission = ["granted", "prompt", "denied"].includes(permission.state)
            ? permission.state : "prompt";
          publishGpsProbeState();
          if (permission.state === "denied" && watching) handleGpsWatchError({ code: 1 });
        });'''
    source = replace_once(source, old_permission_change, new_permission_change,
                          "react to geolocation permission changes")
    required = [
        "function handleGpsWatchError(error)",
        'NaviGPS.start(handleGpsPosition, handleGpsWatchError)',
        'gpsRecovering ? "GPS再取得中" : "GPS測位中"',
        'if (permission.state === "denied" && watching) handleGpsWatchError({ code: 1 });',
        "if (gpsRecovering) { gpsRecovering = false; updateGpsControls(); }",
    ]
    missing = [item for item in required if item not in source]
    if missing:
        raise ValueError("GPS recovery patch incomplete: " + ", ".join(missing))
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
        try: os.unlink(temp)
        except OSError: pass
        raise

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    path = args.app_dir / "js/app.js"
    if not path.is_file():
        raise SystemExit("Missing js/app.js")
    before = path.read_text(encoding="utf-8")
    after = patch_app(before)
    if after != before:
        write_atomic(path, after)
    print("GPS watch error recovery patch " + ("applied" if after != before else "already applied"))

if __name__ == "__main__":
    main()
