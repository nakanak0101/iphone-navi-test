# Firebase Hosting: iPhone-only setup notes

Last checked: 2026-12-14

## Verified account/project state

- Firebase project ID: `iphone-navi`
- Firebase project number: `750641898048`
- Firebase project lifecycle state: `ACTIVE`
- Firebase Hosting site ID: `iphone-navi`
- Default Hosting URL: `https://iphone-navi.web.app`
- Firebase CLI login was previously completed successfully in Cloud Shell.

The Hosting site already exists. It does not need to be provisioned again.

## Deployment safety

No deployment is performed by the setup script.

- PR #2, #6 and #7 remain Draft and unmerged.
- Firebase preview deployment is manual opt-in only.
- The preview channel is fixed to `iphone-navi-preview` and expires after 3 days.
- No live-channel deployment is configured.
- GitHub Pages steps remain restricted to pushes to `main`.
- Dispatch only from branch `docs/firebase-hosting-iphone-only-setup-20261210`; do not dispatch this workflow from `main`.

## Authentication design: Workload Identity Federation

This branch uses GitHub OIDC with Google Workload Identity Federation (WIF), not a downloadable service-account JSON key.

The trust condition requires all of the following:
- Repository: `nakanak0101/iphone-navi-test`
- Branch: `docs/firebase-hosting-iphone-only-setup-20261210`
- Event: `workflow_dispatch`
- Workflow file: `.github/workflows/deploy-chiba.yml`

The setup script also updates an existing OIDC provider, rather than leaving an earlier, broader condition in place.

Benefits:
- No long-lived private key is created or stored in GitHub.
- GitHub receives short-lived credentials for the approved workflow invocation.
- The service account is granted the Firebase Hosting product role and Service Usage Consumer role.
- Firebase Hosting currently does not support custom roles, so the service account receives the predefined Hosting Admin role. This role includes `firebasehosting.sites.create` and `firebasehosting.sites.delete` at the project level; the service account therefore has broader authority than this workflow uses. The workflow itself only deploys to the named non-live preview channel and never calls site create/delete operations. Treat the service account's site-deletion capability as a residual risk, and keep the workflow branch and provider condition protected.

The workflow uses the Google-maintained `google-github-actions/auth@v3` action pinned to commit `7c6bc770dae815cd3e89ee6cdf493a5fab2cc093`. Firebase CLI runs with Application Default Credentials.

## One-time Google Cloud setup (iPhone steps)

Use Safari and sign in to the Google account that has permission to create IAM resources in project `iphone-navi`.

1. Open [Google Cloud Console](https://console.cloud.google.com/?project=iphone-navi).
2. Open Cloud Shell (terminal icon near the top of the page) and wait until the terminal is ready.
3. Paste this single command into Cloud Shell:

```bash
git clone --depth 1 --branch docs/firebase-hosting-iphone-only-setup-20261210 https://github.com/nakanak0101/iphone-navi-test.git iphone-navi-wif && cd iphone-navi-wif && bash tools/setup_firebase_wif.sh
```

Before accepting any permission prompt, confirm the project shown is `iphone-navi`. The script independently checks both the project ID and project number `750641898048`, and stops if they do not match.

The script:
- Enables the required IAM, IAM Credentials, Security Token Service, and Firebase Hosting APIs.
- Creates the Workload Identity Pool and deploy service account if they are missing.
- Creates or updates the GitHub OIDC provider with the repository, branch, manual-event, and exact-workflow restrictions.
- Grants the service-account federation binding and the required project roles.
- Prints the two GitHub repository variables needed below.

This changes Google Cloud IAM/API configuration. It does **not** create or export a service-account key, deploy Firebase Hosting, publish GitHub Pages, or merge a pull request. The active Google account needs permission to enable APIs and administer IAM. Re-running the script is supported; it refreshes the OIDC provider restrictions.

## One-time GitHub repository variables

Open [GitHub Actions variables](https://github.com/nakanak0101/iphone-navi-test/settings/variables/actions) in Safari and create these **repository variables** (not secrets), using the exact values printed by Cloud Shell:

- `GCP_WIF_PROVIDER`: the full provider resource name.
- `GCP_WIF_SERVICE_ACCOUNT`: the deploy service-account email.

These are resource identifiers, not credentials. Do not create `FIREBASE_SERVICE_ACCOUNT_IPHONE_NAVI`; the WIF workflow does not use it.

## Manual preview deployment (separate approval step)

Do not do this as part of the initial IAM setup.

Only after the setup is complete and you explicitly decide to publish a temporary public preview:
1. Open the repository's Actions tab.
2. Select `Build and publish iPhone NAVI Chiba offline package`.
3. Select branch `docs/firebase-hosting-iphone-only-setup-20261210`.
4. Set `deploy_firebase_preview` to `true`.
5. Start the run.

The workflow builds the Chiba package, authenticates through GitHub OIDC, and deploys only to `iphone-navi-preview`. The preview URL is public to anyone who knows it and uses the real Firebase project resources. Do not put private content in the preview.

A successful deployment is not proof of successful offline navigation on an actual iPhone. iPhone Safari checks for PWA behavior, MapLibre/PMTiles rendering, offline storage, and memory use remain a separate test.

## Official references

- [Firebase CLI: Application Default Credentials in CI](https://firebase.google.com/docs/cli#use-the-cli-with-ci-systems)
- [Google GitHub Actions Auth: Workload Identity Federation](https://github.com/google-github-actions/auth)
- [Firebase Hosting preview channels](https://firebase.google.com/docs/hosting/test-preview-deploy)
- [Firebase IAM permissions and Hosting role limitations](https://firebase.google.com/docs/projects/iam/permissions)
- [Google Cloud: Workload Identity Federation provider management](https://docs.cloud.google.com/iam/docs/manage-workload-identity-pools-providers)
- [Google Cloud Shell terminal](https://docs.cloud.google.com/shell/docs/use-cloud-shell-terminal)


## WIF authentication-only verification (no deployment)

The dedicated workflow file is intentionally the existing `.github/workflows/deploy-chiba.yml`, because the Google Workload Identity Provider trust condition is restricted to that exact workflow reference. No additional workflow file is needed.

1. Open the repository's Actions tab.
2. Select **Build and publish iPhone NAVI Chiba offline package**.
3. Select branch `docs/firebase-hosting-iphone-only-setup-20261210`.
4. Run workflow with `verify_firebase_wif=true` and `deploy_firebase_preview=false`.

The verification path runs as a separate lightweight Actions job. It checks the repository variables, authenticates through GitHub OIDC and Google Workload Identity Federation, then calls Cloud Resource Manager `projects.testIamPermissions` to check Hosting read/update permissions and Service Usage Consumer permission. It skips the Chiba map build, does not invoke Firebase CLI, and does not deploy Hosting. A successful permission check confirms the tested project-level permissions, but does not constitute a live end-to-end deployment test or iPhone runtime validation.


## Read-only Firebase Hosting permission verification

The WIF verification mode also calls Cloud Resource Manager `projects.testIamPermissions` as the impersonated deployment service account. It checks these project-level permissions without changing resources:

- `firebasehosting.sites.get`
- `firebasehosting.sites.list`
- `firebasehosting.sites.update`
- `serviceusage.services.use`

The check fails if any permission is missing. It deliberately does not request destructive `firebasehosting.sites.delete` permission or attempt to create a Hosting site/channel, upload a version, create a release, or deploy content.

A successful result confirms that the service account has the required Hosting read/update permission set at the project level. Firebase documents the Hosting Admin role as full read/write access to Hosting resources and lists the `firebasehosting.sites.*` permissions; preview channel creation/deployment itself is a separate API operation. Therefore this read-only check is strong IAM evidence, but it is not a live end-to-end deployment test. No Hosting publication is performed by this verification path.


## GitHub Actions permission boundaries

The workflow keeps the default token scope at `contents: read`. The Chiba build/test job receives only `contents: read`; it does not receive Pages write permission or the GitHub OIDC token permission. Firebase preview publishing is a separate job, gated to the manual dispatch, the named review branch, and the explicit preview input; only that job receives `id-token: write`. GitHub Pages publishing is another separate job, gated to a push on `main`; only that job receives `pages: write` and `id-token: write`. The prepared static site is passed between jobs as a one-day Actions artifact.

This separation reduces the impact of code executed during pull-request build/test runs: those runs do not inherit the publishing job permissions. Google WIF still independently checks repository, branch, event, and exact workflow reference before allowing service-account impersonation.


## Offline PWA delivery and cache audit

The Firebase Hosting target is `_site`. The build copies the app shell, service worker, local MapLibre/PMTiles runtime, local Protomaps glyph/sprite files, catalog and generated Chiba regional package into that directory. The release validator checks the Chiba package files, their byte counts and SHA-256 values for gzip payloads, verifies the PMTiles archive, and checks that every offline glyph/sprite manifest entry resolves to a non-empty local file.

The deploy workflow now applies the same validated runtime patch set used by the runtime-validation workflow before creating `_site`: Japanese address/POI search, Service Worker regional-data cache isolation, graph conversion memory reductions, storage capacity preflight, storage-persistence status, and the Service Worker active/readiness status. The build then gives the Service Worker shell a per-run cache namespace. A guard test checks that the deploy build cannot silently omit this patch sequence.

Firebase Hosting response headers are configured to avoid stale shell/runtime files and to prevent large regional data from being duplicated in the browser's HTTP cache:
- `/sw.js` and `/index.html`: `no-cache, no-store, must-revalidate`.
- `/manifest.webmanifest`, `/js/**`, `/css/**`, `/vendor/**`, `/assets/**`: `no-cache`.
- `/data/catalog.json` and `/data/regions/**`: `no-store`.

The Service Worker caches the app shell, local map runtime, and local glyph/sprite assets. Regional package files and the catalog use network-only requests from the Service Worker; the app's explicit offline region copy is stored in IndexedDB. The download path checks estimated storage capacity first and reports whether persistent storage was granted. Browser storage estimates and persistence grants are advisory and can vary by device/browser; they do not guarantee the data can never be evicted.

The Protomaps font/sprite repository was previously fetched from its moving `main` branch. The deployment patcher now pins it to immutable commit `028c18f713baecad011301ff7a69acc39bcc2ae7` (commit date 2025-10-31) before building. The browser runtime versions remain pinned by the vendor script to MapLibre GL 5.6.2, PMTiles 4.3.0 and Protomaps Basemaps 5.7.2. The pinned asset tree contains 1,024 PBF glyph files (~11.5 MB) and 40 v3/v4 sprite files (~0.15 MB); only the v4 set is selected where present. The offline manifest is generated from the downloaded local files and checked before publishing.

The four browser runtime files are also checked with SHA-256 after download:
- `vendor/maplibre-gl.js`: `1525f971223d81f169f049f1ce50083e6f1643aa6b0ea0716653a550d2d57fc2`
- `vendor/maplibre-gl.css`: `43c1d886b5fdf0aac4e7135bd6f84b823d9f48283a648012665f9be52c01389f`
- `vendor/pmtiles.js`: `afc49d216fd24c0a3c0ff3cd2e0c62d6cdaf062854c3dced778dcab168824f79`
- `vendor/basemaps.js`: `551864f01da1bfe3005e99987197f22f56d0c35f9a10fa1727a889e2434af16d`

A checksum mismatch stops asset preparation before the regional build or publication. These hashes were captured from the successful CI vendoring audit artifact and are enforced by the vendor patcher.

CI validation of these source/build contracts is not an iPhone Safari test. A real-device test is still required for installation, first-run cache population, regional download, offline relaunch, MapLibre/PMTiles rendering, route search, GPS tracking, browser storage eviction behavior, and memory pressure.

### Known release blocker: routing JSON peak memory

A prior Chiba build report (Run #8, source commit `0de7130a30dcff07ce762fdc133095d2303258a3`) recorded 1,944,862 nodes, 4,173,048 directed edges and a compressed routing JSON payload of 77,303,759 bytes. The current app path still decompresses that gzip blob into a complete text string and passes it to `JSON.parse`; the graph conversion's `consume:true` option releases the raw node/edge collections as they are converted, but it does **not** remove the full-text/JSON-parse peak. No current CI run has measured peak memory in iOS WebKit.

The experimental `NAVICSR1` compiler and typed-array routing tests are not yet the production graph loader. They do not yet carry all road-name/route-instruction metadata required by the current navigation UI. Do not infer that the iPhone memory problem is solved by the current PWA/cache changes or by the experimental CSR tests. Before a public Preview is treated as an operational navigation build, validate download and route loading on the supported iPhone models, and either establish a safe measured memory budget for the JSON path or finish and differential-test a production-compatible compact graph path.


## Build-only workflow for iPhone real-device preparation

A dedicated manual input is available for producing the complete Chiba package without publishing it:

1. Open **Actions → Build and publish iPhone NAVI Chiba offline package → Run workflow**.
2. Select branch `docs/firebase-hosting-iphone-only-setup-20261210`.
3. Set `Verify Google WIF authentication only` to **OFF**.
4. Set `Build the complete Chiba iPhone test package and upload it as an artifact; never publish` to **ON**.
5. Set `Deploy the completed build to the fixed Firebase preview channel (never live)` to **OFF**.
6. Start the workflow.

This mode applies the reviewed runtime patches, runs the regression and routing tests, builds the Chiba road graph, POI and address indexes, prepares `_site`, and uploads the complete static site as the `iphone-navi-static-site` Actions artifact for 7 days. It also uploads the Chiba build report and CI diagnostics.

The workflow rejects selecting both build-only and Firebase Preview deployment. When build-only is selected, the Firebase Preview job is explicitly excluded; GitHub Pages deployment remains restricted to a push on `main`. The build job itself has only `contents: read`, with no OIDC or Pages publishing permission. This is the intended handoff point before iPhone Safari testing; download and inspect the artifact before putting it on a device.

The build-only run is not a publication. It does not create a Firebase Hosting release, publish GitHub Pages, or merge PR #7.

## Firebase preview Environment protection

The `deploy-firebase-preview` job targets the GitHub Environment named `firebase-preview`. The saved Environment settings were reviewed from the repository UI screenshots:

- **Deployment branches and tags:** Selected branches and tags; exactly one branch is allowed: `docs/firebase-hosting-iphone-only-setup-20261210`.
- **Allow administrators to bypass configured protection rules:** unchecked.
- **Required reviewers:** OFF; no reviewer is selected. Therefore there is currently no separate human approval step before a Preview deployment. If a trusted second reviewer becomes available, enable Required reviewers, select that account, and enable Prevent self-review. Do not enable it without a person who can actually approve.
- **Wait timer:** OFF.
- **Environment variables/secrets:** none in the Environment itself.
- **Repository variable:** `FIREBASE_PREVIEW_ENVIRONMENT_READY=true` is present in Actions repository variables, alongside the two Google WIF identifiers.

The workflow checks the readiness variable before requesting Google credentials. If it is absent or is not exactly `true`, the Firebase job stops before WIF authentication and before the Firebase CLI runs. GitHub automatically creates an Environment when a workflow first references a name that does not exist; such an automatically created Environment has no protection rules by default. Therefore, the existence of `firebase-preview` alone is not proof of protection. The readiness variable is an extra fail-closed check; it does not create a human approval gate. The currently active deployment protection is the single-branch allowlist plus disabled administrator bypass, not reviewer approval.

GitHub documents that a job referencing an Environment must pass that Environment's configured protection rules before running. See [Managing environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments) and [Deployment protection rules](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments).

## Offline PWA source package audit

The PWA source audit completed successfully in GitHub Actions Run #207:

- Service Worker app-shell dependencies: 17 files, all present.
- Local map runtime: MapLibre GL JS/CSS, PMTiles JS, and Protomaps Basemaps JS (4 files), all present.
- Offline glyph/sprite manifest: 1,044 unique local files, all present.
  - Font glyph ranges: 1,024 PBF files.
  - Sprite variants: 20 files.
  - Glyph/sprite payload: 11,626,803 bytes.
- MapLibre glyph and sprite URL templates resolve to `assets/protomaps/fonts/{fontstack}/{range}.pbf` and `assets/protomaps/sprites/current/dark`.
- The MapLibre adapter creates a PMTiles `FileSource` from the downloaded local file; no public tile-server URL is configured in the adapter.
- Service Worker installation precaches the shell, required map runtime, and local glyph/sprite files. Regional map packages and the catalog bypass Cache Storage and use `cache: "no-store"` to avoid creating a second large browser cache copy.

The Protomaps glyph/sprite archive is pinned to immutable upstream commit `028c18f713baecad011301ff7a69acc39bcc2ae7`; MapLibre GL JS, PMTiles, and Protomaps Basemaps use explicit package versions. Firebase Hosting Cache-Control headers prevent stale Service Worker/app-shell code and browser-cached regional map packages.

`tools/validate_pwa_package.py` now checks these relationships in CI and is also called by the Firebase build immediately before the prepared `_site` artifact is uploaded.

### JSON-path memory optimizations validated in Run #286

The current JSON graph path remains the production route graph. The runtime pipeline now additionally:
- releases each parsed source node record from `raw.nodes` as soon as that node has been copied into the runtime graph, then releases the source dictionary;
- releases each source edge object as its runtime edge is created, then releases the source edge array;
- removes duplicated OSM node `x/y` values and unused per-segment bounding-box fields;
- defers node and GPS segment spatial indexes until first use;
- creates route start/goal overlays by prototype inheritance rather than copying the complete node and adjacency dictionaries.

Run #286 (commit `360baca08a9966513bf5d6dddbd4834b038e10c1`) passed both CI jobs: 30/30 runtime-validation steps and 10/10 PWA source-audit steps. Its targeted regressions include four GPS snap/nearest-node parity queries, 10,000 deterministic spatial-index cell-set equivalence cases, prototype-overlay routing, and the incremental-consumption graph tests. [Run #286](https://github.com/nakanak0101/iphone-navi-test/actions/runs/49300941542).

A separate detailed real-device procedure is in [docs/IPHONE_MEMORY_VALIDATION.md](IPHONE_MEMORY_VALIDATION.md). The estimate of 164,655,328 bytes (~157.0 MiB) in that document is a numeric-field payload estimate under an 8-byte-per-value assumption, not an observed JavaScript/WebKit heap reduction. The complete decompressed JSON string and `JSON.parse` peak still remain. iPhone Safari memory stability is therefore **not yet verified**.

**Scope limitation:** this source audit does not run the full Chiba regional data build, does not publish the final `_site`, and does not replace real iPhone Safari tests. The full Firebase build path has not yet been run end-to-end, and no Preview or live deployment has been performed.

## Repository branch protection review

The repository-level rulesets endpoint returned an empty list. The public branch listing reported `protected: false` for `main`, `integrate/v1.6.2-source-20261205`, and `docs/firebase-hosting-iphone-only-setup-20261210`. This indicates these branches are not protected by a branch-protection rule visible through the branch listing. The GitHub connection could not read the detailed branch-protection endpoint (GitHub API returned 403), and it did not expose the repository Environment listing endpoint. Therefore existing required status checks and Environment settings could not be inspected.

Recommended repository rules:
- Protect `main` and `integrate/v1.6.2-source-20261205` with rulesets requiring pull requests before merging, the `runtime-validation` status check, conversation resolution, and blocking force pushes and branch deletion.
- Require at least one independent approval when another trusted collaborator with write access is available. On a one-person repository, a required approval can make the owner's own pull requests impossible to merge.
- For the Firebase review branch, prevent force pushes and deletion and limit who can push to it. Keep the Environment's exact deployment-branch allowlist and required reviewer as separate controls.
- Do not permit bypass of the rules unless there is a deliberate emergency exception.

The runtime workflow's GitHub Actions check-run name is `runtime-validation`; use that exact context when configuring a required status check. These branch rules protect code changes and workflow definitions. The `firebase-preview` Environment's selected-branch rule is a separate deployment control and should still be configured.
