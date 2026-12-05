# iPhone NAVI V1.6.2 integration branch status

Updated: 2026-12-05 (JST)

## What this branch currently is
This branch is a safe integration workspace branched from improve/routing-barriers-v162. It is not the production branch and is not deployed.

## Confirmed state
- PR #1 remains open and Draft.
- No merge to main was performed.
- No GitHub Pages upload/deploy was performed.
- The existing V1.6.1 source archive and barrier patcher pipeline remain the established CI build source.
- The separately supplied integrated ZIP was inspected and contains an extracted V1.6.2 app tree, but that tree is not yet committed into this repository branch.
- A local integrated ZIP was packaged separately; it must not be interpreted as a GitHub commit or deployable offline release.

## Outstanding code integration
- Port the Japanese POI/address search implementation from the integrated source into a clean, tested V1.6.1 -> V1.6.2 patch.
- Add search patcher idempotence/fail-closed tests to GitHub Actions.
- Reconcile Service Worker cache version handling between the app tree and CI packaging.
- Retain barrier patcher and Collector integration tests and run them against the exact source extracted in CI.

## Release blockers
- Offline map runtime vendor assets are absent from the supplied integrated ZIP.
- Offline glyph/sprite manifest and corresponding payloads are missing.
- Chiba regional PBF-derived PMTiles, road graph, POI index and address index have not been completely generated and validated.
- Service Worker install cannot be considered ready without required vendor assets and manifest.
- iPhone Safari GPS, route guidance and airplane-mode tests have not been executed.

## Required CI acceptance
1. Search patch applies once, then safely re-applies with no file changes.
2. Search regression tests pass against the extracted app.
3. Barrier patch tests and Collector simulation pass against the same extracted app.
4. JavaScript suite, Python routing rules, Python compilation and shell syntax checks pass.
5. Region builder produces all expected Chiba outputs and build-report.
6. PMTiles verification, offline asset manifest generation and release validator pass.
7. Actual iPhone Safari field tests pass before declaring install-ready.

This branch intentionally records current status without claiming tests, regional data or release readiness that have not been verified.
