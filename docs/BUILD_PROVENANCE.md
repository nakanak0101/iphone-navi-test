# Build provenance: PR head vs workflow checkout SHA

Status: documentation clarification for Run `49703370871` (2026-12-16). This document explains the observed SHA difference; it does not change package/runtime behavior.

## Confirmed Run #138 values

| Field | Value |
|---|---|
| GitHub Actions run ID | `49703370871` |
| Run attempt | `1` |
| Event | `pull_request` |
| PR | `#16` |
| PR head SHA | `5e756d1f08fd420be62ca1ec4adcca96c7601da8` |
| Checkout / merge ref SHA | `6cac418bc6c3278eced9b8756210e25ea0334b8f` |
| Base SHA | `b8e5e861f0e76a29ddd1d7587d93ecd2dbabf548` |

The workflow log explicitly shows checkout fetching `refs/remotes/pull/16/merge`, checking out `6cac418...`, and reporting that as `HEAD`. The same log identifies the PR context; GitHub PR metadata reports `5e756d1...` as the PR head and `b8e5e861...` as the base.

Therefore the observed difference is explained by the pull-request merge ref used by the workflow: `6cac418...` represents the synthetic merge checkout of PR head `5e756d1...` into base `b8e5e861...`. It is not evidence, by itself, of a stale or mismatched package.

## Required provenance fields for future builds

Record these values separately rather than overloading a single `sourceCommit` field:

- `workflowSha`: `GITHUB_SHA`; exact commit checked out by this workflow event.
- `prHeadSha`: `github.event.pull_request.head.sha`; source branch commit for a pull-request event, otherwise null.
- `prBaseSha`: `github.event.pull_request.base.sha`; target branch commit for a pull-request event, otherwise null.
- `eventName`: `GITHUB_EVENT_NAME`.
- `workflowRunId`: `GITHUB_RUN_ID`.
- `runAttempt`: `GITHUB_RUN_ATTEMPT`.

For non-pull-request events, preserve the null PR fields and retain `workflowSha` and `eventName`. Do not infer PR head/base values from the merge SHA.

## Compatibility and validation boundary

This is a documentation-only clarification. It does not alter `schemaVersion: 3` routing JSON.gz, the catalog, CSR/NAVICSR1, or application code. CSR remains experimental and default-off.

Run #138 completed its single build-and-validate job successfully. The package `data/build-info.json` and build report currently record `sourceCommit=6cac418...`, consistent with the workflow checkout SHA. The artifact's JavaScript inventory hashes were independently checked against the downloaded ZIP and all 13 entries matched.

This does not establish iPhone Safari behavior or real-device memory/performance. No Pages or Firebase deployment is performed by this documentation change.
