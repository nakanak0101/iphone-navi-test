# Firebase Hosting: iPhone-only setup notes

Last checked: 2026-12-10

## Verified account/project state

The owner verified these facts in Firebase Cloud Shell:

- Firebase project ID: `iphone-navi`
- Firebase project number: `750641898048`
- Firebase project lifecycle state: `ACTIVE`
- Firebase Hosting site ID: `iphone-navi`
- Default Hosting URL: `https://iphone-navi.web.app`
- Firebase CLI login completed successfully for the account shown in Cloud Shell.

The Hosting site already exists. It does not need to be provisioned again.

## Why the previous command failed

The command:

```sh
firebase hosting:channel:list --site iphone-navi --project iphone-navi
```

returned:

```
Error: Not in a Firebase app directory (could not locate firebase.json)
```

This is a local working-directory/configuration error. The CLI was running from the Cloud Shell home directory, where there was no `firebase.json`. It does not mean the Firebase project or Hosting site is missing.

This branch adds:

- `firebase.json`: points Firebase Hosting at the generated static output directory `_site`.
- `.firebaserc`: sets `iphone-navi` as the default Firebase project alias.

The existing build workflow already assembles the static website into `_site` on its GitHub Actions runner. The repository root itself is not the generated website.

## Deployment safety

No deployment is performed by this configuration or documentation change.

Do not add a live-channel deploy step or deploy on merge. The intended first milestone is a manually gated Firebase Hosting **preview channel** only, after the preview workflow and credentials have been reviewed and explicitly approved. The workflow input defaults to `false`, the preview step is restricted to branch `docs/firebase-hosting-iphone-only-setup-20261210`, and the channel is fixed to `iphone-navi-preview` (never `live`).

The existing PR #2 and PR #6 must remain Draft and unmerged. Do not publish GitHub Pages or deploy Firebase Hosting from either PR.

## Preview workflow behavior

The existing `.github/workflows/deploy-chiba.yml` is reused so the validated Chiba build and its generated `_site` directory are not duplicated.

- The `workflow_dispatch` input `deploy_firebase_preview` is Boolean and defaults to `false`.
- Firebase deployment runs only when the event is manual, the input is explicitly `true`, the ref is exactly `docs/firebase-hosting-iphone-only-setup-20261210`, and the repository secret is present.
- The action is pinned to the verified Firebase action commit `500ac625ca2dd40cbd15f7659af953801858032a` (release v0.11.0).
- The channel is hard-coded to `iphone-navi-preview`, expires after 3 days, and PR auto-comments are disabled.
- No `repoToken` is supplied. The URL is recorded in the workflow summary.
- Firebase preview URLs are public to anyone who has the URL and the preview serves the real Firebase project backend. Do not put private content in the preview. The current app is static; review backend interactions if Firebase services are added later.
- The existing GitHub Pages steps in the integration workflow remain restricted to pushes to `main`; this PR branch's manual run does not meet those conditions.

Important: the repository's current **main-branch** copy of `deploy-chiba.yml` predates this guarded configuration and has unconditional GitHub Pages steps for `workflow_dispatch`. When manually running this workflow, select the branch `docs/firebase-hosting-iphone-only-setup-20261210` in the GitHub Actions branch selector. **Never select `main`** for this workflow; that would run the old main-branch workflow and publish GitHub Pages.

## Authentication approach

Firebase's official GitHub integration documentation describes `firebase init hosting:github`. It creates a deploy-capable service account, stores its JSON key as a GitHub repository secret, and generates workflow files. The generated workflow must be reviewed before use: its optional live deployment behavior must remain disabled for this project.

For a manual static Hosting preview deployment, the documented service-account roles are:

- Firebase Hosting Admin: `roles/firebasehosting.admin`
- Firebase Authentication Admin: `roles/firebaseauth.admin` (the action may add preview domains to Auth authorized domains)
- Service Usage API Keys Viewer: `roles/serviceusage.apiKeysViewer`
- Service Usage Consumer: `roles/serviceusage.serviceUsageConsumer` (needed by current firebase-tools releases to verify that the Hosting API is enabled before deployment).

The upstream action's older service-account guide does not yet list Service Usage Consumer, but an open upstream issue reports that firebase-tools 15.34.1 and later require it for deploys. We include it to avoid a predictable 403 with the action's default `firebaseToolsVersion: latest`.

Do not grant Cloud Run Viewer (`roles/run.viewer`) unless the Hosting configuration later adds rewrites to Cloud Run or Cloud Functions; the current static site has no such rewrite.

The service-account JSON key is a long-lived secret. Never commit it, paste it into chat, or put it in a repository file. Store it only as the GitHub repository Actions secret `FIREBASE_SERVICE_ACCOUNT_IPHONE_NAVI`. If the CLI setup is used, let Firebase CLI write the secret directly to GitHub. If creating it manually, copy the JSON directly into that GitHub secret field and then remove the downloaded key file from the iPhone's Downloads/Files location when it is no longer needed.

Workload Identity Federation is generally preferable to long-lived service-account keys for Google Cloud, but the Firebase Hosting deploy action's documented setup currently uses a service-account JSON key. Do not switch authentication methods without verifying that the exact Firebase deploy action supports the chosen method.

## Remaining gates

1. Confirm this branch's `firebase.json` and `.firebaserc` are accepted by Firebase CLI from the repository root.
2. Review the manually gated preview step and run static workflow validation.
3. Create and register the least-privilege service-account secret `FIREBASE_SERVICE_ACCOUNT_IPHONE_NAVI`; the key must never be committed or pasted into chat.
4. Do not configure live-channel deployment.
5. Only after explicit approval, dispatch the workflow from branch `docs/firebase-hosting-iphone-only-setup-20261210` with `deploy_firebase_preview=true`. Do not dispatch from `main`.
6. Open the preview URL on iPhone Safari and validate the PWA shell, map assets, offline install behavior, and memory constraints. A successful deployment alone is not proof of iPhone compatibility.

## Official references

- Firebase Hosting GitHub integration: https://firebase.google.com/docs/hosting/github-integration
- Firebase CLI reference: https://firebase.google.com/docs/cli/
- Firebase Hosting deploy action service-account setup: https://github.com/FirebaseExtended/action-hosting-deploy/blob/main/docs/service-account.md
- Pinned action release: https://github.com/FirebaseExtended/action-hosting-deploy/releases/tag/v0.11.0
