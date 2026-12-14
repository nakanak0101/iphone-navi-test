#!/usr/bin/env python3
"""Static safety checks for the Firebase Hosting WIF preview workflow."""

from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[1]
workflow = (ROOT / ".github/workflows/deploy-chiba.yml").read_text(encoding="utf-8")
firebase = json.loads((ROOT / "firebase.json").read_text(encoding="utf-8"))
firebaserc = json.loads((ROOT / ".firebaserc").read_text(encoding="utf-8"))
setup = (ROOT / "tools/setup_firebase_wif.sh").read_text(encoding="utf-8")
docs = (ROOT / "docs/FIREBASE_HOSTING_IPHONE_ONLY_SETUP.md").read_text(encoding="utf-8")

assert firebase["hosting"]["public"] == "_site"
assert firebaserc["projects"]["default"] == "iphone-navi"

assert re.search(
    r"workflow_dispatch:\s+inputs:\s+deploy_firebase_preview:\s+"
    r"description:.*?\s+required: false\s+type: boolean\s+default: false",
    workflow,
    re.DOTALL,
), "Preview input must be Boolean and default to false"

branch = "docs/firebase-hosting-iphone-only-setup-20261210"
auth_sha = "7c6bc770dae815cd3e89ee6cdf493a5fab2cc093"
preview_condition = (
    "github.event_name == 'workflow_dispatch' && "
    "inputs.deploy_firebase_preview == true && "
    f"github.ref == 'refs/heads/{branch}'"
)

assert f'GITHUB_REF" != "refs/heads/{branch}' in workflow
assert "GCP_WIF_PROVIDER" in workflow
assert "GCP_WIF_SERVICE_ACCOUNT" in workflow
assert f"uses: google-github-actions/auth@{auth_sha}" in workflow
assert "workload_identity_provider: ${{ vars.GCP_WIF_PROVIDER }}" in workflow
assert "service_account: ${{ vars.GCP_WIF_SERVICE_ACCOUNT }}" in workflow
assert "firebase-tools@15.34.1 hosting:channel:deploy iphone-navi-preview" in workflow
assert "--site iphone-navi --project iphone-navi --expires 3d --non-interactive" in workflow
assert "FIREBASE_SERVICE_ACCOUNT_IPHONE_NAVI" not in workflow
assert "channelId: live" not in workflow
assert f"if: {preview_condition}" in workflow

assert 'REPO="nakanak0101/iphone-navi-test"' in setup
assert f'BRANCH="{branch}"' in setup
assert 'WORKFLOW_PATH=".github/workflows/deploy-chiba.yml"' in setup
assert "attribute.workflow_ref=assertion.workflow_ref" in setup
assert "assertion.workflow_ref == '$WORKFLOW_REF'" in setup
assert "providers update-oidc" in setup, "Existing providers must be tightened on rerun"
assert "providers create-oidc" in setup
assert all(len(name) <= 32 for name in re.findall(r'--display-name="([^"]+)"', setup))
assert "PROJECT_NUMBER" in setup and "ACTUAL_PROJECT_NUMBER" in setup
assert "Waiting for service account visibility" in setup
assert "sleep \"$delay\"" in setup
assert "gcloud services enable iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com firebasehosting.googleapis.com" in setup
assert "roles/firebasehosting.admin" in setup
assert "roles/serviceusage.serviceUsageConsumer" in setup
assert "iam.workloadIdentityUser" in setup
assert "iam.serviceAccountKeys.create" not in setup
assert "Do not create `FIREBASE_SERVICE_ACCOUNT_IPHONE_NAVI`" in docs
assert "git clone --depth 1 --branch" in docs
assert f"Branch: `{branch}`" in docs
assert "Workflow file: `.github/workflows/deploy-chiba.yml`" in docs

for step_name in (
    "Configure GitHub Pages",
    "Upload GitHub Pages artifact",
    "Deploy to GitHub Pages",
):
    pattern = (
        rf"- name: {re.escape(step_name)}\s+"
        r"if: github\.event_name == 'push' && github\.ref == 'refs/heads/main'"
    )
    assert re.search(pattern, workflow), f"{step_name} must remain guarded to main push"

print("Firebase Hosting WIF preview guardrails: PASS")


# A dedicated, manual WIF authentication test must not deploy or run the map build.
wif_test = (ROOT / ".github/workflows/verify-firebase-wif.yml").read_text(encoding="utf-8")
assert "workflow_dispatch:" in wif_test
assert "id-token: write" in wif_test
assert "contents: read" in wif_test
assert "google-github-actions/auth@" + auth_sha in wif_test
assert "GCP_WIF_PROVIDER" in wif_test
assert "GCP_WIF_SERVICE_ACCOUNT" in wif_test
assert "refs/heads/" + branch in wif_test
assert "github-pages" not in wif_test
assert "hosting:channel:deploy" not in wif_test
assert "deploy_firebase_preview" not in wif_test
assert "firebase deploy" not in wif_test
assert "pmtiles" not in wif_test
assert "external_account" in wif_test
