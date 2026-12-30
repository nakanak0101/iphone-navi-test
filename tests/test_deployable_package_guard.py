import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from assert_deployable_package import verify_deployable

def test_clean_release_is_allowed():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "data").mkdir()
        (root / "data/build-info.json").write_text(json.dumps({"buildId": "abc123abc123", "derivedCandidate": False}))
        result = verify_deployable(root)
        assert result["releaseCandidate"] is True

def test_candidate_marker_is_rejected():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "TEST_CANDIDATE_NOT_RELEASE.txt").write_text("TEST ONLY")
        try:
            verify_deployable(root)
        except ValueError as error:
            assert "test-candidate marker" in str(error)
        else:
            raise AssertionError("candidate marker was not rejected")

def test_derived_candidate_is_rejected_recursively():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "data").mkdir()
        (root / "data/build-info.json").write_text(json.dumps({
            "buildId": "abc123abc123",
            "provenance": {"derivedCandidate": True}
        }))
        try:
            verify_deployable(root)
        except ValueError as error:
            assert "derivedCandidate is true" in str(error)
        else:
            raise AssertionError("derivedCandidate was not rejected")

def test_candidate_zip_is_rejected():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with zipfile.ZipFile(root / "candidate.zip", "w") as archive:
            archive.writestr("nested/TEST_CANDIDATE_NOT_RELEASE.txt", "test")
        try:
            verify_deployable(root)
        except ValueError as error:
            assert "archive contains test-candidate marker" in str(error)
        else:
            raise AssertionError("candidate ZIP marker was not rejected")

if __name__ == "__main__":
    test_clean_release_is_allowed()
    test_candidate_marker_is_rejected()
    test_derived_candidate_is_rejected_recursively()
    test_candidate_zip_is_rejected()
    print("PASS: clean release allowed; marker, derivedCandidate and nested ZIP marker all block deployment")
