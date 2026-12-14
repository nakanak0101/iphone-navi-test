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


## Firebase preview Environment approval gate

The `deploy-firebase-preview` job targets the GitHub Environment named `firebase-preview`. Configure this Environment in repository Settings before enabling the final readiness variable:

1. Open **Settings → Environments → New environment** and create `firebase-preview`.
2. Under **Deployment protection rules**, enable **Required reviewers**. Add a trusted reviewer who is not the person starting the workflow. If **Prevent self-review** is enabled, at least one other account with repository read access must be available to approve the deployment.
3. Under **Deployment branches and tags**, choose **Selected branches and tags** and allow only `docs/firebase-hosting-iphone-only-setup-20261210`. Do not choose **No restriction**.
4. When available, disable **Allow administrators to bypass configured protection rules**.
5. Save the Environment settings. Then open **Settings → Secrets and variables → Actions → Variables** and add the repository variable `FIREBASE_PREVIEW_ENVIRONMENT_READY=true`.

The workflow checks this readiness variable before requesting Google credentials. If it is absent or is not exactly `true`, the Firebase job stops before WIF authentication and before the Firebase CLI runs. GitHub automatically creates an Environment when a workflow first references a name that does not exist; such an automatically created Environment has no protection rules by default. Therefore, the existence of `firebase-preview` alone is not proof of protection. The readiness variable is only an extra fail-closed check; it does not replace the Environment's Required reviewers or branch restrictions. Do not set it until the Environment rules have actually been saved and reviewed.

GitHub documents that a job referencing an Environment must pass that Environment's protection rules before running. Required reviewers are available for public repositories, including on GitHub Free; only one configured reviewer needs to approve. Prevent self-review means the person who started the run cannot approve it. See [Managing environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments) and [Deployment protection rules](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments).

## Repository branch protection review

The repository-level rulesets endpoint returned an empty list. The public branch listing reported `protected: false` for `main`, `integrate/v1.6.2-source-20261205`, and `docs/firebase-hosting-iphone-only-setup-20261210`. This indicates these branches are not protected by a branch-protection rule visible through the branch listing. The GitHub connection could not read the detailed branch-protection endpoint (GitHub API returned 403), and it did not expose the repository Environment listing endpoint. Therefore existing required status checks and Environment settings could not be inspected.

Recommended repository rules:
- Protect `main` and `integrate/v1.6.2-source-20261205) with rulesets requiring pull requests before merging, the `runtime-validation` status check, conversation resolution, and blocking force pushes and branch deletion.
- Require at least one independent approval when another trusted collaborator with write access is available. On a one-person repository, a required approval can make the owner's own pull requests impossible to merge.
- For the Firebase review branch, prevent force pushes and deletion and limit who can push to it. Keep the Environment's exact deployment-branch allowlist and required reviewer as separate controls.
- Do not permit bypass of the rules unless there is a deliberate emergency exception.

The runtime workflow's GitHub Actions check-run name is `runtime-validation`; use that exact context when configuring a required status check. These branch rules protect code changes and workflow definitions. The `firebase-preview` Environment's selected-branch rule is a separate deployment control and should still be configured.
