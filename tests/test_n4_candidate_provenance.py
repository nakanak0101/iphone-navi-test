from pathlib import Path
import json
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from write_n4_candidate_provenance import apply,verify,INCLUDED_PRS,INTEGRATION_BRANCH,MARKER

class N4CandidateProvenanceTests(unittest.TestCase):
    def make_package(self,root):
        (root/"data").mkdir(parents=True)
        (root/"data/build-info.json").write_text(json.dumps({
            "schemaVersion":1,"buildId":"0123456789ab","runtimeJs":{},"catalog":{}
        }),encoding="utf-8")

    def test_build_info_and_marker_share_exact_pr_commit_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.make_package(root)
            result=apply(root)
            info=json.loads((root/"data/build-info.json").read_text(encoding="utf-8"))
            self.assertEqual(info["integrationBranch"],INTEGRATION_BRANCH)
            self.assertEqual(info["integrationHead"],"1dd8699a8f0d6601426382dceabdccae0bcef0a9")
            self.assertEqual(info["parentArtifactRunId"],"52740415122")
            self.assertEqual(info["sourceCommit"],"2dd82148fcfb3ac4df286d6b32fc0483c91b3d77")
            self.assertEqual(info["includedPrs"],INCLUDED_PRS)
            self.assertTrue(info["derivedCandidate"])
            self.assertEqual(result["includedPrNumbers"],[x["number"] for x in INCLUDED_PRS])
            self.assertIn("NOT A RELEASE",(root/MARKER).read_text(encoding="utf-8"))
            self.assertEqual(verify(root),result)

    def test_missing_or_changed_marker_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.make_package(root);apply(root)
            (root/MARKER).write_text("different",encoding="utf-8")
            with self.assertRaises(ValueError):verify(root)

    def test_missing_pr_or_release_flag_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.make_package(root);apply(root)
            p=root/"data/build-info.json";info=json.loads(p.read_text(encoding="utf-8"))
            info["includedPrs"]=info["includedPrs"][:-1]
            p.write_text(json.dumps(info),encoding="utf-8")
            with self.assertRaises(ValueError):verify(root)

if __name__=="__main__":unittest.main(verbosity=2)
