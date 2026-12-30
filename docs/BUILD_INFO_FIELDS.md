# BUILD_INFO_FIELDS.md

This document defines the source and event provenance fields in data/build-info.json for N4-derived test candidates.

| Field | Meaning | Rule |
|---|---|---|
| githubSha | Exact repository commit checked out by the workflow that generated this package | 40-character lowercase Git SHA |
| event | GitHub Actions event that built the candidate | For example push or pull_request |
| prHeadSha | Head commit of the pull request that triggered this build | Only set for pull_request; null for push |
| baseSha | Base commit of the pull request that triggered this build | Only set for pull_request; null for push |
| integrationHead | Head commit of the N4 cumulative integration source branch used as the candidate baseline | 40-character lowercase Git SHA |
| parentArtifactRunId | Workflow run ID that produced the source artifact consumed by the integration build | Numeric workflow run ID |
| sourceCommit | Commit from which the source package artifact was built (PR #86 map-first candidate head) | 40-character lowercase Git SHA |
| runId / runAttempt | Current workflow run and retry attempt that generated this package | Strings |
| includedPrs | Explicit list of Draft PR numbers and exact head commits incorporated into the derived test candidate | PR numbers and commit SHAs must be unique |
| sourceArtifactRunId | Compatibility alias for parentArtifactRunId in existing N4 reports | Must match parentArtifactRunId |
| integrationBranch | Name of the disposable cumulative integration branch | Does not mean merged or deployed |
| derivedCandidate | True for any cumulative test candidate | Deploy guard must reject it |

## Event semantics

For a push event, prHeadSha and baseSha are null. A push to the N4 integration branch is not itself a pull request and must not reuse the head/base values of the PR that supplied the source package.

For a pull_request event, prHeadSha and baseSha are the actual values from github.event.pull_request.head.sha and github.event.pull_request.base.sha.

## N4 source lineage (Run #169)

- integrationBranch: integration/run169-n4-cumulative-device-candidate-20261231
- integrationHead: 1dd8699a8f0d6601426382dceabdccae0bcef0a9
- parentArtifactRunId: 52740415122
- sourceCommit: 2dd82148fcfb3ac4df286d6b32fc0483c91b3d77
- includedPrs: exact PR heads recorded in data/build-info.json and TEST_CANDIDATE_NOT_RELEASE.txt.

The candidate's githubSha remains the workflow checkout commit; it is not a substitute for integrationHead or sourceCommit.

## Verification

Both tools/verify_build_info.py and tools/verify_final_package.py enforce these rules on the final extracted ZIP. A push package with prHeadSha/baseSha populated, invalid source SHA, missing parent run ID, or duplicated included PR number/commit fails verification.

No value in this file indicates that an individual Draft PR was merged. The cumulative package is disposable test output only.
