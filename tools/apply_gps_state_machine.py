GPS_VARS_OLD = '  let safeModeFirstGpsFixPending = false, gpsPermissionDenied = false;\n'
GPS_VARS_NEW = '  let safeModeFirstGpsFixPending = false, gpsPermissionDenied = false;\n  let gpsState = "idle";\n  let userWantsGps = false;\n  let gpsPermissionApiState = "unknown";\n  let gpsPermissionObject = null;\n  let gpsPermissionChangeHandler = null;\n  let gpsLastActivityAt = 0;\n  let gpsWatchStartedAt = 0;\n  let gpsLastWatchdogRestartAt = 0;\n  let gpsWatchdogTimer = null;\n  const GPS_WATCHDOG_INTERVAL_MS = 5000;\n  const GPS_WATCHDOG_STALE_MS = 20000;\n  const GPS_WATCHDOG_RESTART_LIMIT_MS = 30000;\n  const GPS_PERMISSION_GUIDANCE = "位置情報が許可されていません。設定アプリ→プライバシーとセキュリティ→位置情報サービス→Safari で許可してください";\n'
GPS_DIAG_OLD = '    lastErrorCode: null, permission: "prompt", branch: "none"\n  };'
GPS_DIAG_NEW = '    lastErrorCode: null, permission: "prompt", branch: "none", state: "idle"\n  };'
PUBLISH_OLD = '      "lastErrorCode", "permission", "branch"]) setGpsProbe(key, gpsDiagnosticState[key]);'
PUBLISH_NEW = '      "lastErrorCode", "permission", "branch", "state"]) setGpsProbe(key, gpsDiagnosticState[key]);'
PERMISSION_HELPERS = '  function applyGpsPermissionState(permissionState) {\n    const value = ["granted", "prompt", "denied"].includes(permissionState)\n      ? permissionState : "prompt";\n    gpsPermissionApiState = value;\n    gpsDiagnosticState.permission = value;\n    if (value === "denied") {\n      if (watching) handleGpsWatchError({ code: 1 });\n      else if (userWantsGps) {\n        gpsPermissionDenied = true;\n        setGpsState("denied");\n        status(GPS_PERMISSION_GUIDANCE);\n      }\n    } else if (value === "granted" && userWantsGps && !watching) {\n      gpsPermissionDenied = false;\n      startGpsWatch({ userInitiated: false });\n    }\n    publishGpsProbeState();\n  }\n\n  async function refreshGpsPermissionDiagnostic() {\n    if (!navigator.geolocation) {\n      gpsPermissionApiState = "unsupported";\n      gpsDiagnosticState.permission = "unsupported";\n      publishGpsProbeState();\n      return;\n    }\n    if (!navigator.permissions || typeof navigator.permissions.query !== "function") {\n      gpsPermissionApiState = "unknown";\n      gpsDiagnosticState.permission = "prompt";\n      publishGpsProbeState();\n      return;\n    }\n    try {\n      const permission = await navigator.permissions.query({ name: "geolocation" });\n      if (permission !== gpsPermissionObject) {\n        if (gpsPermissionObject && gpsPermissionChangeHandler &&\n            typeof gpsPermissionObject.removeEventListener === "function") {\n          gpsPermissionObject.removeEventListener("change", gpsPermissionChangeHandler);\n        }\n        gpsPermissionObject = permission || null;\n        gpsPermissionChangeHandler = null;\n        if (permission && typeof permission.addEventListener === "function") {\n          gpsPermissionChangeHandler = () => applyGpsPermissionState(permission.state);\n          permission.addEventListener("change", gpsPermissionChangeHandler);\n        }\n      }\n      applyGpsPermissionState(permission && permission.state);\n    } catch (_) {\n      gpsPermissionApiState = "unknown";\n      gpsDiagnosticState.permission = "prompt";\n      publishGpsProbeState();\n    }\n  }\n'
GPS_FUNCTIONS = '  function setGpsState(nextState) {\n    const allowed = ["idle", "requesting", "active", "waiting-signal", "denied", "error"];\n    gpsState = allowed.includes(nextState) ? nextState : "error";\n    gpsDiagnosticState.state = gpsState;\n    publishGpsProbeState();\n    updateGpsControls();\n  }\n\n  function updateGpsControls() {\n    const stopButton = $("stopGpsBtn");\n    const gpsStatus = $("gpsWatchStatus");\n    const locateButton = $("locateBtn");\n    if (stopButton) stopButton.disabled = !watching;\n    if (gpsStatus) {\n      const labels = {\n        idle: "GPS停止中",\n        requesting: "GPS測位を要求中（許可待ち）",\n        active: "GPS測位中",\n        "waiting-signal": "GPS信号を待っています",\n        denied: "GPS停止中 · 位置情報が許可されていません",\n        error: "GPSエラー · 再開操作を待っています"\n      };\n      gpsStatus.textContent = labels[gpsState] || "GPS停止中";\n    }\n    if (locateButton) locateButton.setAttribute("aria-label", "現在地へ移動");\n  }\n\n  function stopGpsWatchdog() {\n    if (gpsWatchdogTimer !== null) {\n      clearInterval(gpsWatchdogTimer);\n      gpsWatchdogTimer = null;\n    }\n  }\n\n  function restartGpsWatch(reason) {\n    if (!userWantsGps || !watching || document.visibilityState !== "visible") return false;\n    if (gpsPermissionApiState === "denied") return false;\n    const now = Date.now();\n    const lastActivity = Math.max(gpsLastActivityAt, gpsWatchStartedAt);\n    if (!lastActivity || now - lastActivity < (reason === "visibility"\n      ? GPS_WATCHDOG_RESTART_LIMIT_MS : GPS_WATCHDOG_STALE_MS)) return false;\n    if (now - gpsLastWatchdogRestartAt < GPS_WATCHDOG_RESTART_LIMIT_MS) return false;\n\n    gpsLastWatchdogRestartAt = now;\n    // Keep the Safe Mode first-fix policy and user camera-interaction state.\n    NaviGPS.stop();\n    watching = false;\n    setGpsState("requesting");\n    status("GPS信号が途切れたため、測位を再接続しています");\n    return startGpsWatch({ userInitiated: false, watchdogRestart: true });\n  }\n\n  function startGpsWatchdog() {\n    if (gpsWatchdogTimer !== null) return;\n    gpsWatchdogTimer = setInterval(() => {\n      if (document.visibilityState !== "visible" || !watching || !userWantsGps) return;\n      const lastActivity = Math.max(gpsLastActivityAt, gpsWatchStartedAt);\n      if (lastActivity && Date.now() - lastActivity >= GPS_WATCHDOG_STALE_MS) {\n        restartGpsWatch("watchdog");\n      }\n    }, GPS_WATCHDOG_INTERVAL_MS);\n  }\n\n  function handleGpsWatchError(error) {\n    recordGpsDiagnosticError(error);\n    const code = Number(error && error.code);\n    if (code === 1) {\n      NaviGPS.stop();\n      watching = false;\n      gpsPermissionDenied = true;\n      safeModeFirstGpsFixPending = false;\n      gpsFilter.reset();\n      progressMonitor = NaviNavigation.createProgressMonitor();\n      stopGpsWatchdog();\n      setGpsState("denied");\n      status(GPS_PERMISSION_GUIDANCE);\n      return;\n    }\n    if (code === 2 || code === 3) {\n      gpsPermissionDenied = false;\n      setGpsState(watching ? "waiting-signal" : "error");\n      status(watching ? "GPS信号を待っています" : "GPSを開始できませんでした");\n      return;\n    }\n    NaviGPS.stop();\n    watching = false;\n    gpsPermissionDenied = false;\n    stopGpsWatchdog();\n    setGpsState("error");\n    status("GPSを開始できませんでした。◎を押して再開してください");\n  }\n\n  function startGpsWatch(options = {}) {\n    const userInitiated = options.userInitiated !== false;\n    if (userInitiated) userWantsGps = true;\n    if (watching) return true;\n    if (!userWantsGps) return false;\n    if (gpsPermissionApiState === "denied") {\n      gpsPermissionDenied = true;\n      setGpsState("denied");\n      status(GPS_PERMISSION_GUIDANCE);\n      return false;\n    }\n\n    gpsPermissionDenied = false;\n    gpsFilter.reset();\n    progressMonitor = NaviNavigation.createProgressMonitor();\n    const safeModeMap = !graph.region && NaviMapLibre.isReady();\n    if (!options.watchdogRestart) {\n      safeModeFirstGpsFixPending = safeModeMap;\n      if (safeModeMap) NaviMapLibre.resetUserInteraction();\n    }\n\n    // Set pending state before watchPosition because unsupported browsers can\n    // invoke the error callback synchronously from NaviGPS.start().\n    watching = true;\n    gpsWatchStartedAt = Date.now();\n    gpsLastActivityAt = gpsWatchStartedAt;\n    setGpsState("requesting");\n    const started = NaviGPS.start(handleGpsPosition, handleGpsWatchError);\n    if (!started && gpsState === "requesting") {\n      watching = false;\n      setGpsState("error");\n      status("GPSを開始できませんでした");\n    } else if (started) {\n      startGpsWatchdog();\n      if (gpsState === "requesting") status("GPS測位を要求しました（許可待ち）");\n    }\n    refreshGpsPermissionDiagnostic();\n    updateGpsControls();\n    return watching;\n  }\n\n  function stopGpsWatch(announce = true) {\n    userWantsGps = false;\n    NaviGPS.stop();\n    watching = false;\n    safeModeFirstGpsFixPending = false;\n    gpsPermissionDenied = false;\n    gpsLastActivityAt = 0;\n    gpsWatchStartedAt = 0;\n    gpsLastWatchdogRestartAt = 0;\n    stopGpsWatchdog();\n    gpsFilter.reset();\n    progressMonitor = NaviNavigation.createProgressMonitor();\n    setGpsState("idle");\n    if (announce) status("GPSを停止しました");\n  }\n\n  function locateCurrentPosition() {\n    if (watching) {\n      if (NaviMapLibre.isReady() && NaviMapLibre.centerOnGps({ zoom: 14 })) {\n        status("現在地へ移動しました");\n      } else {\n        status(gpsState === "denied" ? GPS_PERMISSION_GUIDANCE : "現在地を取得中です");\n      }\n      return;\n    }\n    if (gpsPermissionApiState === "denied") {\n      userWantsGps = true;\n      gpsPermissionDenied = true;\n      setGpsState("denied");\n      status(GPS_PERMISSION_GUIDANCE);\n      return;\n    }\n    startGpsWatch({ userInitiated: true });\n  }\n\n  function recordGpsWatchSignal(filtered) {\n    gpsLastActivityAt = Date.now();\n    setGpsState(filtered && filtered.accepted ? "active" : "waiting-signal");\n  }\n\n  function handleGpsVisibilityChange() {\n    if (document.visibilityState !== "visible" || !watching || !userWantsGps) return;\n    restartGpsWatch("visibility");\n  }\n  document.addEventListener("visibilitychange", handleGpsVisibilityChange);\n\n'
HANDLE_OLD = '  function handleGpsPosition(raw){\n    const filtered=gpsFilter.push(raw);\n    recordGpsDiagnostic(raw, filtered);'
HANDLE_NEW = '  function handleGpsPosition(raw){\n    const filtered=gpsFilter.push(raw);\n    recordGpsWatchSignal(filtered);\n    if (filtered.accepted) gpsPermissionDenied = false;\n    recordGpsDiagnostic(raw, filtered);'

#!/usr/bin/env python3
"""Apply an explicit GPS watch state machine to the Run #169 PR-D candidate."""
import argparse
import stat
import tempfile
from pathlib import Path

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise ValueError(f"{label}: expected one exact anchor, found {count}")
    return source.replace(old, new, 1)

def patch_app(source: str) -> str:
    complete = (
        "function handleGpsWatchError(error)" in source and
        "function recordGpsWatchSignal(filtered)" in source and
        "gpsLastWatchdogRestartAt" in source and
        'gpsDiagnosticState.state = gpsState' in source and
        "GPS測位を要求しました（許可待ち）" in source
    )
    if complete:
        return source
    if "function handleGpsWatchError(error)" in source:
        raise ValueError("Partial/unknown GPS state-machine patch already present; refusing to stack another patch")
    source = replace_once(source, GPS_VARS_OLD, GPS_VARS_NEW, "GPS state variables")
    source = replace_once(source, GPS_DIAG_OLD, GPS_DIAG_NEW, "GPS diagnostic state")
    source = replace_once(source, PUBLISH_OLD, PUBLISH_NEW, "GPS diagnostic state publication")
    permission_start = source.index("  async function refreshGpsPermissionDiagnostic() {")
    permission_end = source.index("  function refreshBootProbe(startupKind) {", permission_start)
    source = source[:permission_start] + PERMISSION_HELPERS + source[permission_end:]
    gps_start = source.index("  function updateGpsControls() {")
    gps_end = source.index("  function handleGpsPosition(raw){", gps_start)
    source = source[:gps_start] + GPS_FUNCTIONS + source[gps_end:]
    source = replace_once(source, HANDLE_OLD, HANDLE_NEW, "mark signal state on GPS callback")
    required = [
        "function applyGpsPermissionState(permissionState)",
        'gpsPermissionApiState === "denied"',
        "function restartGpsWatch(reason)",
        "GPS_WATCHDOG_STALE_MS = 20000",
        "GPS_WATCHDOG_RESTART_LIMIT_MS = 30000",
        "userWantsGps = false;",
        "recordGpsWatchSignal(filtered)",
        "gpsPermissionChangeHandler = () => applyGpsPermissionState(permission.state)"
    ]
    missing = [item for item in required if item not in source]
    if missing:
        raise ValueError("GPS state-machine patch incomplete: " + ", ".join(missing))
    return source

def patch_diagnostics(source: str) -> str:
    if 'state: ["idle", "requesting", "active", "waiting-signal", "denied", "error"]' in source:
        return source
    source = replace_once(source,
        '      branch: ["region", "maplibre", "legacy", "none"]',
        '      branch: ["region", "maplibre", "legacy", "none"],\n      state: ["idle", "requesting", "active", "waiting-signal", "denied", "error"]',
        "add GPS state enum to diagnostics allow-list")
    source = replace_once(source,
        '      lastErrorCode: null, permission: "prompt", branch: "none" },',
        '      lastErrorCode: null, permission: "prompt", branch: "none", state: "idle" },',
        "initialize GPS diagnostic state")
    source = replace_once(source,
        '        " · branch=" + s.gps.branch,',
        '        " · branch=" + s.gps.branch + " · state=" + s.gps.state,',
        "display GPS diagnostic state")
    return source

def write_atomic(path: Path, content: str) -> None:
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd, temp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with open(temp, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
        __import__("os").chmod(temp, mode)
        __import__("os").replace(temp, path)
    except Exception:
        try:
            __import__("os").unlink(temp)
        except OSError:
            pass
        raise

def patch_dir(root: Path) -> bool:
    targets = {
        root / "js/app.js": patch_app,
        root / "js/stage-diagnostics.js": patch_diagnostics,
    }
    staged = {}
    for path, transform in targets.items():
        if not path.is_file():
            raise FileNotFoundError("Missing " + str(path))
        before = path.read_text(encoding="utf-8")
        staged[path] = (before, transform(before))
    changed = any(before != after for before, after in staged.values())
    for path, (before, after) in staged.items():
        if before != after:
            write_atomic(path, after)
    return changed

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    changed = patch_dir(args.app_dir)
    print("GPS state-machine patch " + ("applied" if changed else "already applied"))

if __name__ == "__main__":
    main()
