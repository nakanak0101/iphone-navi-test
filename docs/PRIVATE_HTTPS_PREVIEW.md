# iPhone NAVI private HTTPS preview (clean branch)

This PR is intentionally isolated from production and Pages deployment.

## Create a preview artifact
1. Open Actions -> "iPhone NAVI private preview package".
2. Run workflow with an explicit source ref (branch, tag or commit SHA).
3. Optionally provide the expected SHA256 for `iphone_navi_v1_6.zip`.
4. Wait for success. The artifact name is `iphone-navi-preview-<run-id>`, expires after 3 days.
5. The workflow records the resolved source SHA and source archive checksum in `build-info.json`, and writes/validates `SHA256SUMS`.

This workflow is deliberately workflow_dispatch only. It does not run on untrusted PR code, does not request Pages permissions, and has no Pages deploy job.

## Serve from Codespaces
The devcontainer uses a Python image so the static server runtime exists at container creation. Port 4173 is configured Private.
In the Codespaces terminal run:

```bash
bash .devcontainer/start-preview.sh <run-id> iphone-navi-preview-<run-id>
```

The script validates the named run's workflow, completed/success state, commit SHA, build metadata, run ID, artifact name, and every file checksum before serving. It uses the Codespaces-provided GitHub token through `gh`; do not run `gh auth login` unless the token is genuinely absent.

Never change the port visibility to Public. The HTTPS forwarding origin is separate from GitHub Pages and its browser storage. It will have independent Service Worker, Cache Storage and IndexedDB state; it is not a transparent copy of the production origin's existing storage.

## Rebuild targeting
Use an explicit commit/ref. Do not point this workflow to a mutable "latest" artifact and do not hardcode Run #165. Keep artifact short-lived and record the source provenance on every run.

## Safety
- No Pages setting or deployment changes.
- No production source changes.
- No app runtime change in this preview-only PR.
- Draft/Open only; do not merge.
