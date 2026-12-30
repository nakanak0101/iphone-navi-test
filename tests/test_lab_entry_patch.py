from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from apply_lab_entry_patch import patch

PACKAGE=Path(sys.argv[1]) if len(sys.argv)>1 else None
if len(sys.argv)>1:sys.argv=sys.argv[:1]

class DecompressLabEntryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if PACKAGE is None:raise RuntimeError("package directory argument is required")
        cls.source=(PACKAGE/"index.html").read_text(encoding="utf-8")
    def test_link_is_inside_diagnostics_details(self):
        result=patch(self.source)
        start=result.index('<details id="diagnosticsPanel">')
        end=result.index("</details>",start)
        link=result.index('id="openDecompressMemoryLab"',start,end)
        self.assertGreater(link,start)
        self.assertLess(link,end)
        self.assertIn('href="./decompress-memory-lab.html"',result)
    def test_idempotent_and_fail_closed(self):
        once=patch(self.source)
        self.assertEqual(patch(once),once)
        broken=once.replace('id="openDecompressMemoryLab"','id="openDecompressMemoryLab" href="https://bad.invalid"',1)
        self.assertEqual(patch(broken),broken)
        partial=self.source.replace('id="copyGpsDiagnostics"','id="copyGpsDiagnosticsBROKEN"')
        with self.assertRaises(ValueError):patch(partial)

if __name__=="__main__":unittest.main(verbosity=2)
