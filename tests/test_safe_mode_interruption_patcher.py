from __future__ import annotations
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_safe_mode_patch import patch_app_dir as apply_safe
from apply_safe_mode_map_only_patch import patch_app_dir as apply_map
from apply_safe_mode_interruption_patch import patch_app_dir as apply_interruption


def main() -> None:
    archive = ROOT / "iphone_navi_v1_6.zip"
    with tempfile.TemporaryDirectory(prefix="navi-safe-interruption-") as temp:
        root = Path(temp)
        with zipfile.ZipFile(archive) as package:
            package.extractall(root)
        app_dir = root / "iphone_navi_v1_6"
        apply_safe(app_dir)
        apply_map(app_dir)
        assert apply_interruption(app_dir)
        source = (app_dir / "js" / "app.js").read_text(encoding="utf-8")
        required = (
            "GRAPH_BOOT_FAILURES_KEY",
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
        for token in required:
            assert token in source, token
        helper_start = source.index("const GRAPH_BOOT_FAILURES_KEY")
        helper_end = source.index("function beginGraphBootAttempt", helper_start)
        helper_code = source[helper_start:helper_end].lower()
        for forbidden in ("gps", "destination", "searchword", "latitude", "longitude"):
            assert forbidden not in helper_code, forbidden
        assert apply_interruption(app_dir) is False, "patch must be idempotent"
        print("PASS: interruption/failure-count patch applies to V1.6.1 and is idempotent")


if __name__ == "__main__":
    main()
