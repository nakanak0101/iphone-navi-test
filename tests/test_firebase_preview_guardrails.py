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
runtime_workflow = (ROOT / ".github/workflows/validate-runtime.yml").read_text(encoding="utf-8")

assert firebase["hosting"]["public"] == "_site"
assert firebaserc["projects"]["default"] == "iphone-navi"

assert re.search(
    r"deploy_firebase_preview:\s+"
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
assert "hosting:channel:deploy iphone-navi-preview" in workflow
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
assert "firebasehosting.sites.create" in docs and "firebasehosting.sites.delete" in docs
assert "residual risk" in docs
assert "roles/serviceusage.serviceUsageConsumer" in setup
assert "iam.workloadIdentityUser" in setup
assert "iam.serviceAccountKeys.create" not in setup
assert "Do not create `FIREBASE_SERVICE_ACCOUNT_IPHONE_NAVI`" in docs
assert "git clone --depth 1 --branch" in docs
assert f"Branch: `{branch}`" in docs
assert "Workflow file: `.github/workflows/deploy-chiba.yml`" in docs

# Publishing permissions are isolated from build/test and PR jobs.
assert "permissions:\n  contents: read\n\nconcurrency:" in workflow
build_job = workflow.split("  build-and-deploy:", 1)[1].split("\n  verify-firebase-wif:", 1)[0]
assert "permissions:\n      contents: read" in build_job
assert "id-token: write" not in build_job
assert "pages: write" not in build_job
assert "  deploy-firebase-preview:" in workflow
preview_job = workflow.split("  deploy-firebase-preview:", 1)[1].split("\n  deploy-github-pages:", 1)[0]
assert "      id-token: write" in preview_job
assert "      pages: write" not in preview_job
pages_job = workflow.split("  deploy-github-pages:", 1)[1]
assert "    if: github.event_name == 'push' && github.ref == 'refs/heads/main'" in pages_job
assert "      contents: read\n      pages: write\n      id-token: write" in pages_job
assert "needs: build-and-deploy" in pages_job
assert "iphone-navi-static-site" in workflow
assert "include-hidden-files: true" in workflow
assert "environment:\\n      name: firebase-preview" in preview_job
assert "url: ${{ steps.firebase_preview.outputs.preview_url }}" in preview_job
assert "FIREBASE_PREVIEW_ENVIRONMENT_READY" in preview_job
assert 'test "${PREVIEW_ENVIRONMENT_READY:-}" = "true"' in preview_job
assert "Configure the firebase-preview protection rules first" in preview_job
assert "automatically creates an Environment" in docs
assert "FIREBASE_PREVIEW_ENVIRONMENT_READY=true" in docs
assert '"docs/**"' in runtime_workflow
assert "protected: false" in docs

# Authentication-only path must use the already allowlisted workflow and never deploy.
assert re.search(
    r"verify_firebase_wif:\s+description:.*?\s+required: false\s+type: boolean\s+default: false",
    workflow,
    re.DOTALL,
), "WIF verification input must be Boolean and default false"
assert "github.event_name == 'workflow_dispatch' && inputs.verify_firebase_wif == true" in workflow
assert "  verify-firebase-wif:" in workflow
assert "id: google_auth_verify_only" in workflow
assert "token_format: access_token" in workflow
assert "access_token_lifetime: 600s" in workflow
assert "cloudresourcemanager.googleapis.com/v1/projects/iphone-navi:testIamPermissions" in workflow
assert '"firebasehosting.sites.update"' in workflow
assert '"serviceusage.services.use"' in workflow
assert "Firebase Hosting preview permission check (read-only): PASS" in workflow
assert "No Firebase Hosting resource was created or modified; no deployment was performed." in workflow
assert "firebasehosting.sites.delete" not in workflow
assert "firebasehosting.sites.create" not in workflow
assert "verify-firebase-wif" in workflow
assert "if: ${{ !(github.event_name == 'workflow_dispatch' && inputs.verify_firebase_wif == true) }}" in workflow
assert "hosting:channel:deploy iphone-navi-preview" in workflow
assert "deploy_firebase_preview == true" in workflow

print("Firebase Hosting WIF preview guardrails: PASS")
