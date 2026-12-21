#!/usr/bin/env python3
"""Exercise the downloader patch against the exact extracted pinned application."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_download_lifetime_patch import patch_data_manager

class DownloadLifetimePatchTests(unittest.TestCase):
    def test_exact_pinned_data_manager_patch_and_idempotency(self):
        if len(sys.argv) < 2:
            self.fail("Usage: test_download_lifetime_patch.py <extracted-app-dir>")
        app_dir = Path(sys.argv[1]).resolve()
        target = app_dir / "js" / "data-manager.js"
        self.assertTrue(target.is_file(), "pinned V1.6.1 data-manager.js is present")
        original = target.read_text(encoding="utf-8")
        patched = patch_data_manager(original)
        self.assertNotEqual(patched, original, "candidate patch should apply to pristine V1.6.1 source")
        self.assertIn("chunks.length=0;", patched)
        self.assertIn("async function downloadAndStoreFile(file,region,version,baseBytes,total,signal,onProgress)", patched)
        self.assertIn("let digestInput=await blob.arrayBuffer()", patched)
        self.assertIn("digestInput=null;", patched)
        self.assertIn("blob=null;", patched)
        self.assertIn("const stored=await downloadAndStoreFile", patched)
        self.assertNotIn("const blob=await readWithProgress(res,file,received,total,signal,onProgress)", patched)
        self.assertEqual(patch_data_manager(patched), patched, "second application must be a no-op")

    def test_unknown_source_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_data_manager("async function download(){}")

if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
