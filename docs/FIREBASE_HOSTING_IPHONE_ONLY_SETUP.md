# Firebase Hosting: iPhone-only setup notes

Last checked: 2026-12-10

## Verified account/project state

- Firebase project ID: `iphone-navi`
- Firebase project number: `750641898048`
- Firebase project lifecycle state: `ACTIVE`
- Firebase Hosting site ID: `iphone-navi`
- Default Hosting URL: `https://iphone-navi.web.app`
- Firebase CLI login completed successfully in Cloud Shell.

The Hosting site already exists. It does not need to be provisioned again.

## Deployment safety

No deployment is performed by this configuration.

- PR #2, #6 and #7 remain Draft and unmerged.
- Firebase deployment is manual opt-in only.
- The preview channel is fixed to `iphone-navi-preview` and expires after 3 days.
- No live-channel deployment is configured.
- GitHub Pages steps remain restricted to pushes to `main`.
- Dispatch only from branch `docs/firebase-hosting-iphone-only-setup-20261210`; do not dispatch this workflow from `main`.

## Authentication design: Workload Identity Federation

This branch uses GitHub OIDC with Google Workload Identity Federation (WIF), not a downloadable service-account JSON key.

Benefits:
- No long-lived private key is created or stored in GitHub.
- GitHub receives short-lived credentials for the approved workflow invocation.
- The provider admission condition restricts the repository, branch, and manual workflow event.
- The Google service account receives only the Firebase Hosting deployment and Service Usage roles needed by this static Hosting preview.

The workflow uses the Google-maintained `google-github-actions/auth@v3` action pinned to commit `7c6bc770dae815cd3e89ee6cdf493a5fab2cc093`. Firebase CLI runs with Application Default Credentials, which Firebase recommends for CI.

## One-time Google Cloud setup

Run the following script in Google Cloud Shell while signed into the Google account that owns project `iphone-navi`:

```bash
bash tools/setup_firebase_wif.sh
```

The script is idempotent: it creates the WIF pool, OIDC provider, and deploy service account only if missing; applies the repository/branch/event restriction; grants the minimum configured roles; and prints the two GitHub repository variables required below. It does not create or export a service-account key and does not deploy the site.

If Cloud Shell is not already in the repository, first open the repository branch in GitHub and use Cloud Shell's editor/terminal to obtain this branch. Do not run a similarly named script downloaded from an untrusted source.

## One-time GitHub repository variables

Open [GitHub Actions variables](https://github.com/nakanak0101/iphone-navi-test/settings/variables/actions) and create these **repository variables** (not secrets):

- `GCP_WIF_PROVIDER`: the full provider resource name printed by the setup script.
- `GCP_WIF_SERVICE_ACCOUNT`: the service-account email printed by the setup script.

These are resource identifiers, not credentials. Do not create `FIREBASE_SERVICE_ACCOUNT_IPHONE_NAVI`; the WIF workflow does not use it.

## Manual preview deployment

After the Google setup and repository variables are complete, open the Actions workflow, select branch `docs/firebase-hosting-iphone-only-setup-20261210`, choose `deploy_firebase_preview=true`, and run it only after explicitly deciding to publish a temporary public preview.

The workflow builds the Chiba package, authenticates through GitHub OIDC, and deploys only to `iphone-navi-preview`. The preview URL is public to anyone who knows it and uses the real Firebase project resources. Do not put private content in the preview.

## Remaining verification

- Run the setup script once in the intended Google Cloud project.
- Confirm both GitHub repository variables are present.
- Run CI/static checks.
- Only after explicit approval, manually dispatch the preview workflow from the allowlisted branch.
- Open the resulting preview URL in iPhone Safari and verify PWA behavior, MapLibre/PMTiles rendering, offline storage, and memory use.

A successful deployment is not proof of successful offline navigation on an actual iPhone.

## Official references

- [Firebase CLI: Application Default Credentials in CI](https://firebase.google.com/docs/cli#use-the-cli-with-ci-systems)
- [Google GitHub Actions Auth: Workload Identity Federation](https://github.com/google-github-actions/auth)
- [Firebase Hosting preview channels](https://firebase.google.com/docs/hosting/test-preview-deploy)
