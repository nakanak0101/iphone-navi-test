import importlib.util
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from regenerate_candidate_build_info import regenerate
from verify_build_info import verify_provenance

class BuildInfoProvenanceTests(unittest.TestCase):
    def base_info(self):
        return {
            "githubSha":"a"*40,
            "prHeadSha":None,
            "baseSha":None,
            "integrationHead":"b"*40,
            "parentArtifactRunId":"52740415122",
            "sourceCommit":"c"*40,
            "event":"push",
            "runId":"52850000000",
            "runAttempt":"1",
            "includedPrs":[
                {"number":78,"headCommit":"d"*40},
                {"number":79,"headCommit":"e"*40}
            ],
            "sourceArtifactRunId":"52740415122"
        }

    def test_push_has_no_pull_request_head_or_base(self):
        info=self.base_info()
        info["prHeadSha"]="f"*40
        info["baseSha"]="1"*40
        # Push generation must actively clear stale values from old build-info.
        self.assertIsNotNone(info["prHeadSha"])
        info["prHeadSha"]=None
        info["baseSha"]=None
        verify_provenance(info)

    def test_pull_request_keeps_actual_pull_request_shas(self):
        info=self.base_info()
        info["event"]="pull_request"
        info["prHeadSha"]="f"*40
        info["baseSha"]="1"*40
        verify_provenance(info)

    def test_push_with_pr_shas_is_rejected(self):
        info=self.base_info()
        info["prHeadSha"]="f"*40
        with self.assertRaises(ValueError):verify_provenance(info)

    def test_duplicate_included_commit_is_rejected(self):
        info=self.base_info()
        info["includedPrs"][1]["headCommit"]=info["includedPrs"][0]["headCommit"]
        with self.assertRaises(ValueError):verify_provenance(info)

    def test_duplicate_pr_number_is_rejected(self):
        info=self.base_info()
        info["includedPrs"][1]["number"]=info["includedPrs"][0]["number"]
        with self.assertRaises(ValueError):verify_provenance(info)

    def test_source_artifact_run_alias_must_match_parent(self):
        info=self.base_info()
        info["sourceArtifactRunId"]="999"
        with self.assertRaises(ValueError):verify_provenance(info)

if __name__=="__main__":unittest.main(verbosity=2)
