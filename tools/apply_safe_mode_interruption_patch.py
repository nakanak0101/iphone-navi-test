#!/usr/bin/env python3
"""Distinguish confirmed pagehide interruption from graph crashes and count retries."""
from __future__ import annotations
import argparse
from pathlib import Path
import sys

MARKER = 'const GRAPH_BOOT_MARKER_KEY = "iphone-navi:graph-boot:v1";'
FAILURE_KEY = 'const GRAPH_BOOT_FAILURES_KEY = "iphone-navi:graph-boot-failures:v1";'

HELPERS = r'''  function readGraphBootFailureCount() {
    try {
      const value = Number(localStorage.getItem(GRAPH_BOOT_FAILURES_KEY));
      return Number.isSafeInteger(value) && value >= 0 ? value : 0;
    } catch (_) {
      graphBootSafeMode = true;
      return 0;
    }
  }

  function writeGraphBootFailureCount(count) {
    try {
      localStorage.setItem(GRAPH_BOOT_FAILURES_KEY, String(Math.max(0, Math.floor(count))));
      return true;
    } catch (_) {
      graphBootSafeMode = true;
      return false;
    }
  }

  function recordGraphBootFailure(marker) {
    if (!marker || marker.interruptedByUser === true) return readGraphBootFailureCount();
    if (marker.failureCountRecorded === true) return readGraphBootFailureCount();
    const current = readGraphBootFailureCount();
    const candidate = Number.isSafeInteger(marker.failureCount) && marker.failureCount > 0
      ? marker.failureCount : current + 1;
    const count = Math.max(current, candidate);
    if (!writeGraphBootFailureCount(count)) return current;
    marker.failed = true;
    marker.failureCountRecorded = true;
    try {
      localStorage.setItem(GRAPH_BOOT_MARKER_KEY, JSON.stringify(marker));
    } catch (_) {
      graphBootSafeMode = true;
    }
    return count;
  }

  function consumeGraphBootUserInterruption(marker) {
    if (!marker || marker.interruptedByUser !== true) return false;
    try {
      localStorage.removeItem(GRAPH_BOOT_MARKER_KEY);
      graphBootAttempt = null;
      return true;
    } catch (_) {
      graphBootSafeMode = true;
      return false;
    }
  }

  function markGraphBootUserInterrupted(signal) {
    if (!graphBootAttempt || graphBootAttempt.failed ||
        graphBootAttempt.failureCountRecorded || graphBootAttempt.interruptedByUser) return false;
    graphBootAttempt.interruptedByUser = true;
    graphBootAttempt.interruptionSignal = signal;
    graphBootAttempt.interruptedAt = Date.now();
    try {
      localStorage.setItem(GRAPH_BOOT_MARKER_KEY, JSON.stringify(graphBootAttempt));
      return true;
    } catch (_) {
      graphBootSafeMode = true;
      return false;
    }
  }

  function graphBootSafeModeMessage(message) {
    const count = readGraphBootFailureCount();
    if (count < 2) return message;
    return message + " 同じ失敗が" + count +
      "回続いています。設定から保存済み道路データを削除して再ダウンロードしてください。" +
      " CSR方式は実験フラグがONの場合だけ試せます（既定OFF）。";
  }

  document.addEventListener("visibilitychange", () => {
    if (!graphBootAttempt || graphBootAttempt.failed ||
        graphBootAttempt.interruptedByUser) return;
    if (document.visibilityState === "hidden") {
      graphBootAttempt.visibilityHiddenAt = Date.now();
      try {
        localStorage.setItem(GRAPH_BOOT_MARKER_KEY, JSON.stringify(graphBootAttempt));
      } catch (_) {
        graphBootSafeMode = true;
      }
    } else if (document.visibilityState === "visible" && graphBootAttempt.visibilityHiddenAt) {
      graphBootAttempt.visibilityRestoredAt = Date.now();
      try {
        localStorage.setItem(GRAPH_BOOT_MARKER_KEY, JSON.stringify(graphBootAttempt));
      } catch (_) {
        graphBootSafeMode = true;
      }
    }
  });

  window.addEventListener("pagehide", event => {
    if (event && event.persisted) return;
    if (!graphBootAttempt || graphBootAttempt.failed ||
        graphBootAttempt.failureCountRecorded) return;
    // pagehide confirms document departure; hidden-only does not suppress crash detection.
    markGraphBootUserInterrupted(
      graphBootAttempt.visibilityHiddenAt ? "visibilitychange+pagehide" : "pagehide"
    );
  });
'''


def patch_app(source: str) -> str:
    if "function graphBootSafeModeMessage(message)" in source:
        required = (
            FAILURE_KEY,
            "function recordGraphBootFailure(marker)",
            "function consumeGraphBootUserInterruption(marker)",
            "function markGraphBootUserInterrupted(signal)",
            'document.addEventListener("visibilitychange"',
            'window.addEventListener("pagehide"',
            "failureCount: readGraphBootFailureCount() + 1",
            "consumeGraphBootUserInterruption(priorGraphBootAttempt)",
            "recordGraphBootFailure(priorGraphBootAttempt)",
            "CSR方式は実験フラグがONの場合だけ試せます（既定OFF）。",
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("Safe Mode interruption patch is incomplete: " + ", ".join(missing))
        return source

    if source.count(MARKER) != 1:
        raise ValueError("Expected one existing graph boot marker key")
    if source.count("function beginGraphBootAttempt(region)") != 1:
        raise ValueError("Expected one graph boot attempt initializer")

    patched = source.replace(MARKER, MARKER + "\n  " + FAILURE_KEY, 1)
    begin = "  function beginGraphBootAttempt(region) {"
    if patched.count(begin) != 1:
        raise ValueError("Expected one graph boot attempt insertion point")
    patched = patched.replace(begin, HELPERS + "\n" + begin, 1)

    marker_old = '''      startedAt,
      attemptedAt: startedAt
    };'''
    marker_new = '''      startedAt,
      attemptedAt: startedAt,
      failureCount: readGraphBootFailureCount() + 1,
      failureCountRecorded: false,
      failed: false,
      interruptedByUser: false,
      visibilityHiddenAt: null,
      visibilityRestoredAt: null
    };'''
    if patched.count(marker_old) != 1:
        raise ValueError("Expected the map-only startup marker shape")
    patched = patched.replace(marker_old, marker_new, 1)

    clear_start = patched.index("  function clearGraphBootAttempt()")
    clear_end = patched.index("  function showGraphBootSafeMode(message)", clear_start)
    clear = patched[clear_start:clear_end]
    old_remove = "      localStorage.removeItem(GRAPH_BOOT_MARKER_KEY);"
    new_remove = (
        "      localStorage.removeItem(GRAPH_BOOT_FAILURES_KEY);\n"
        "      localStorage.removeItem(GRAPH_BOOT_MARKER_KEY);"
    )
    if clear.count(old_remove) != 1:
        raise ValueError("Expected one boot-marker cleanup operation")
    clear = clear.replace(old_remove, new_remove, 1)
    patched = patched[:clear_start] + clear + patched[clear_end:]

    show_start = patched.index("  function showGraphBootSafeMode(message)")
    show_end = patched.index("\n  }", show_start) + len("\n  }")
    show = patched[show_start:show_end]
    if "status(message);" not in show:
        raise ValueError("Expected Safe Mode status output")
    show = show.replace(
        "    graphBootSafeMode = true;",
        "    graphBootSafeMode = true;\n"
        "    recordGraphBootFailure(graphBootAttempt);\n"
        "    const safeMessage = graphBootSafeModeMessage(message);",
        1
    )
    show = show.replace("messageNode.textContent = message;", "messageNode.textContent = safeMessage;", 1)
    show = show.replace("status(message);", "status(safeMessage);", 1)
    patched = patched[:show_start] + show + patched[show_end:]

    startup_old = (
        '  const priorGraphBootAttempt = readGraphBootAttempt();\n'
        '  if (priorGraphBootAttempt) {'
    )
    startup_new = (
        '  let priorGraphBootAttempt = readGraphBootAttempt();\n'
        '  if (priorGraphBootAttempt?.interruptedByUser === true) {\n'
        '    if (consumeGraphBootUserInterruption(priorGraphBootAttempt)) priorGraphBootAttempt = null;\n'
        '  }\n'
        '  if (priorGraphBootAttempt) {\n'
        '    recordGraphBootFailure(priorGraphBootAttempt);'
    )
    if patched.count(startup_old) != 1:
        raise ValueError("Expected one Safe Mode startup decision point")
    patched = patched.replace(startup_old, startup_new, 1)
    return patched


def patch_app_dir(app_dir: Path) -> bool:
    path = app_dir / "js" / "app.js"
    if not path.is_file():
        raise FileNotFoundError(path)
    before = path.read_text(encoding="utf-8")
    after = patch_app(before)
    if before == after:
        return False
    path.write_text(after, encoding="utf-8", newline="\n")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    changed = patch_app_dir(args.app_dir)
    print("Safe Mode interruption recovery " + ("applied" if changed else "already applied"))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
