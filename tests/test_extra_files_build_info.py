from pathlib import Path
import json
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from generate_runtime_build_id import generate
from regenerate_candidate_build_info import regenerate
from verify_build_info import verify as verify_build
from verify_final_package import verify as verify_final
from write_n4_candidate_provenance import apply as write_provenance

class ExtraFilesBuildInfoTests(unittest.TestCase):
    def make_package(self,root):
        for rel in ["data","js","css"]:
            (root/rel).mkdir(parents=True,exist_ok=True)
        (root/"index.html").write_text("<html>navi</html>",encoding="utf-8")
        (root/"css/navi.css").write_text("body{margin:0}",encoding="utf-8")
        (root/"manifest.webmanifest").write_text('{"name":"test"}',encoding="utf-8")
        (root/"js/app.js").write_text("window.appReady=true;",encoding="utf-8")
        (root/"js/build-id.js").write_text('window.NAVI_BUILD_ID = "000000000000";\n',encoding="utf-8")
        (root/"sw.js").write_text(
            'const BUILD_ID = "000000000000";\n'
            'const CACHE = "iphone-navi-shell-" + (BUILD_ID || "dev");\n'
            'const SHELL = ["./index.html","./css/navi.css","./manifest.webmanifest","./js/build-id.js","./js/app.js"];\n'
            'const REQUIRED_RUNTIME = [];\n',encoding="utf-8")
        (root/"data/catalog.json").write_text('{"regions":{}}',encoding="utf-8")
        (root/"data/build-info.json").write_text('{"schemaVersion":1}',encoding="utf-8")
        (root/"decompress-memory-lab.html").write_text("<html>manual lab</html>",encoding="utf-8")

    def build(self,root):
        build_id=generate(root)
        info=regenerate(root,github_sha="a"*40,pr_head_sha="b"*40,base_sha="c"*40,
                        event="push",run_id="42",run_attempt="1",
                        integration_head="d"*40,parent_artifact_run_id="52740415122",source_commit="e"*40)
        write_provenance(root)
        info=json.loads((root/"data/build-info.json").read_text(encoding="utf-8"))
        return build_id,info

    def test_extra_file_is_recorded_and_verified_without_entering_runtime_js(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.make_package(root)
            build_id,info=self.build(root)
            self.assertEqual(info["buildId"],build_id)
            self.assertIn("decompress-memory-lab.html",info["extraFiles"])
            self.assertNotIn("decompress-memory-lab.html",info["runtimeJs"])
            self.assertEqual(info["extraFiles"]["decompress-memory-lab.html"]["bytes"],
                             (root/"decompress-memory-lab.html").stat().st_size)
            self.assertEqual(verify_build(root)["buildId"],build_id)
            self.assertEqual(verify_final(root)["buildId"],build_id)

    def test_extra_file_tampering_is_detected_by_both_verifiers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.make_package(root);self.build(root)
            (root/"decompress-memory-lab.html").write_text("<html>changed</html>",encoding="utf-8")
            with self.assertRaises(ValueError):verify_build(root)
            with self.assertRaises(ValueError):verify_final(root)

    def test_missing_extra_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.make_package(root);self.build(root)
            (root/"decompress-memory-lab.html").unlink()
            with self.assertRaises(ValueError):verify_build(root)
            with self.assertRaises(ValueError):verify_final(root)

if __name__=="__main__":unittest.main(verbosity=2)
