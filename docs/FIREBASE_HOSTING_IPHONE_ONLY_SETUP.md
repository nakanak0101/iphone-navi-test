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

Do not add a live-channel deploy step or deploy on merge. The intended first milestone is a manually gated Firebase Hosting **preview channel** only, after the preview workflow and credentials have been reviewed and explicitly approved.

The existing PR #2 and PR #6 must remain Draft and unmerged. Do not publish GitHub Pages or deploy Firebase Hosting from either PR.

## Authentication approach

Firebase's official GitHub integration documentation describes `firebase init hosting:github`. It creates a deploy-capable service account, stores its JSON key as a GitHub repository secret, and generates workflow files. The generated workflow must be reviewed before use: its optional live deployment behavior must remain disabled for this project.

The service-account JSON key is a long-lived secret. Never commit it, paste it into chat, or put it in a repository file. If the CLI setup is used, let Firebase CLI write the secret directly to GitHub. Limit the service account to the permissions required for Hosting preview deployment.

Workload Identity Federation is generally preferable to long-lived service-account keys for Google Cloud, but the Firebase Hosting deploy action's documented setup currently uses a service-account JSON key. Do not switch authentication methods without verifying that the exact Firebase deploy action supports the chosen method.

## Remaining gates

1. Confirm this branch's `firebase.json` and `.firebaserc` are accepted by Firebase CLI from the repository root.
2. Design a separate manual-only preview workflow that builds the Chiba site into `_site` and deploys only to a named preview channel.
3. Add a fail-closed guard: no Firebase deploy unless a manual input explicitly requests preview deployment and the required GitHub secret is present.
4. Do not configure live-channel deployment.
5. Run static validation first; only after explicit approval run a preview deployment.
6. Open the preview URL on iPhone Safari and validate the PWA shell, map assets, offline install behavior, and memory constraints. A successful deployment alone is not proof of iPhone compatibility.

## Official references

- Firebase Hosting GitHub integration: https://firebase.google.com/docs/hosting/github-integration
- Firebase CLI reference: https://firebase.google.com/docs/cli/
- Firebase Hosting deploy action service-account setup: https://github.com/FirebaseExtended/action-hosting-deploy/blob/main/docs/service-account.md
