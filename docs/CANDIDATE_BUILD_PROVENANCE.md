# Derived Run #169 test candidate provenance

The original Run #169 artifact has a correct build-info.json for its original runtime files. A patch applied to app.js creates a derived package and invalidates the original app.js hash record unless build-info is regenerated.

The GPS Safe Mode candidate workflow now runs in this order:

1. Download the immutable Run #169 artifact.
2. Apply the candidate patch to a working copy.
3. Run patcher/runtime tests and JavaScript syntax checks.
4. Regenerate runtimeJs hashes and byte sizes from all final js/*.js files.
5. Preserve the original sourceCommit as the parent package's source build identity and record the source workflow run / patch commit under derivedCandidate.
6. Add a clearly labelled TEST_CANDIDATE_NOT_RELEASE.txt.
7. Run tools/verify_build_info.py against every runtime JS file, every catalog file, PMTiles chunk hashes and served-file modes.
8. Only then zip and upload the test artifact.

The produced package is a derived test candidate, not a production build or deployment. The original Run #169 artifact remains unchanged.
