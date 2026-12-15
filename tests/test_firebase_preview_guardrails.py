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
memory_validation = (ROOT / "docs/IPHONE_MEMORY_VALIDATION.md").read_text(encoding="utf-8")

assert firebase["hosting"]["public"] == "_site"
assert firebaserc["projects"]["default"] == "iphone-navi"

# PWA shell updates and large regional downloads must not be hidden by HTTP caches.
header_rules = {
    rule["source"]: {
        header["key"].lower(): header["value"]
        for header in rule.get("headers", [])
    }
    for rule in firebase["hosting"].get("headers", [])
}
required_cache_headers = {
    "/sw.js": "no-cache, no-store, must-revalidate",
    "/index.html": "no-cache, no-store, must-revalidate",
    "/manifest.webmanifest": "no-cache",
    "/js/**": "no-cache",
    "/css/**": "no-cache",
    "/vendor/**": "no-cache",
    "/assets/**": "no-cache",
    "/data/catalog.json": "no-store",
    "/data/regions/**": "no-store",
}
for source, value in required_cache_headers.items():
    assert header_rules.get(source, {}).get("cache-control") == value, (
        f"Missing Firebase Cache-Control policy for {source}"
    )

assert re.search(
    r"deploy_firebase_preview:\s+"
    r"description:.*?\s+required: false\s+type: boolean\s+default: false",
    workflow,
    re.DOTALL,
), "Preview input must be Boolean and default to false"

assert re.search(
    r"build_device_package_only:\s+"
    r"description:.*?\s+required: false\s+type: boolean\s+default: false",
    workflow,
    re.DOTALL,
), "Device package input must be Boolean and default to false"
assert "inputs.build_device_package_only == true" in workflow
assert "if: ${{ github.event_name != 'workflow_dispatch' || (inputs.verify_firebase_wif != true && (inputs.build_device_package_only == true || inputs.deploy_firebase_preview == true)) }}" in workflow
assert "Validate manual build mode" in workflow
assert "Choose either build-device-package-only or deploy-firebase-preview, not both." in workflow
assert "Device-test package build only. Firebase and Pages publishing will be skipped." in workflow
assert "retention-days: 7" in workflow

branch = "docs/firebase-hosting-iphone-only-setup-20261210"
auth_sha = "7c6bc770dae815cd3e89ee6cdf493a5fab2cc093"
preview_condition = (
    "github.event_name == 'workflow_dispatch' && "
    "inputs.deploy_firebase_preview == true && "
    "inputs.build_device_package_only != true && "
    "inputs.verify_firebase_wif != true && "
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
assert "if: ${{ " + preview_condition + " }}" in workflow

# The Firebase build must deploy the same validated runtime patches tested by CI.
assert 'name: Apply validated V1.6.2/V1.6.3 runtime patches' in workflow
assert 'python "$GITHUB_WORKSPACE/tools/apply_v162_runtime_patches.py" --app-dir "$APP_DIR"' in workflow
assert 'grep -Fq \'iphone-navi-shell-v163-offline\' "$APP_DIR/sw.js"' in workflow
assert 'grep -Fq \'updateViaCache:"none"\' "$APP_DIR/js/app.js"' in workflow
assert "028c18f713baecad011301ff7a69acc39bcc2ae7" in workflow
assert "validate_pwa_package.py" in workflow
assert "apply_navigation_overlay_memory_patch.py" in runtime_workflow
assert "navigation-overlay-memory.test.js" in runtime_workflow
assert "apply_lazy_spatial_indexes_patch.py" in runtime_workflow
assert "test_lazy_spatial_indexes_patch.py" in runtime_workflow
build_tests = workflow.split("      - name: Run software tests and static checks", 1)[1].split(
    "      - name: Build Chiba map", 1
)[0]
for excluded_test in (
    "app-navigation-integration.test.js",
    "astar-optimality.test.js",
    "builder-contract.test.js",
    "routing-ui.test.js",
):
    assert excluded_test in build_tests, (
        f"V1.6.1 archive-incompatible test must be skipped: {excluded_test}"
    )
assert "Skip app-tree-only contract test not compatible with V1.6.1 archive" in build_tests

for test_name in (
    "test_search_patcher.py",
    "address-search-regression.test.js",
    "test_service_worker_cache_patch.py",
    "test_service_worker_cache_policy.js",
    "test_graph_memory_patch.py",
    "graph-memory-consume.test.js",
    "spatial-index-equivalence.test.js",
    "test_storage_preflight_patch.py",
    "storage-preflight.test.js",
    "test_storage_persistence_patch.py",
    "storage-persistence.test.js",
    "test_pwa_ready_status_patch.py",
    "test_runtime_patch_orchestrator.py",
    "test_vendor_assets_pin_patch.py",
    "test_navigation_overlay_memory_patch.py",
    "test_lazy_spatial_indexes_patch.py",
    "lazy-spatial-indexes.test.js",
    "navigation-overlay-memory.test.js",
):
    assert test_name in build_tests, f"Firebase build must run {test_name}"

prepare_step = workflow.split("      - name: Prepare offline-first static site", 1)[1].split(
    "      - name: Upload prepared iPhone NAVI static site", 1
)[0]
assert 'const CACHE = "iphone-navi-shell-v163-offline";' in prepare_step
assert "run_token" in prepare_step
assert "iphone-navi-shell-v163-offline-" in prepare_step
assert "Expected exactly one validated V1.6.3 Service Worker cache key" in prepare_step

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
assert "Build-only workflow for iPhone real-device preparation" in docs
assert "iphone-navi-static-site" in docs
assert "does not create a Firebase Hosting release" in docs
assert "Offline PWA source package audit" in docs
assert "1,024 PBF files" in docs
assert "full Chiba regional data build" in docs
assert "roles/serviceusage.serviceUsageConsumer" in setup
assert "iam.workloadIdentityUser" in setup
assert "iam.serviceAccountKeys.create" not in setup
assert "Do not create `FIREBASE_SERVICE_ACCOUNT_IPHONE_NAVI`" in docs
assert "git clone --depth 1 --branch" in docs
assert f"Branch: `{branch}`" in docs
assert "Workflow file: `.github/workflows/deploy-chiba.yml`" in docs


# Build-only package mode must never invoke a publishing job.
assert "build_device_package_only == true" in workflow
assert "build_device_package_only != true" in workflow
assert "inputs.deploy_firebase_preview == true" in workflow
assert "github.event_name == 'push' && github.ref == 'refs/heads/main'" in workflow
assert "Deploy to Firebase Hosting preview channel" in workflow
assert "Deploy to GitHub Pages" in workflow
assert "if: github.event_name == 'push' && github.ref == 'refs/heads/main'" in workflow
assert "hosting:channel:deploy iphone-navi-preview" in workflow
assert "--expires 3d" in workflow
assert "pages: write" not in build_job
assert "pages: write" not in preview_job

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
assert "environment:\n      name: firebase-preview" in preview_job
assert "url: ${{ steps.firebase_preview.outputs.preview_url }}" in preview_job
assert "FIREBASE_PREVIEW_ENVIRONMENT_READY" in preview_job
assert 'test "${PREVIEW_ENVIRONMENT_READY:-}" = "true"' in preview_job
assert "Configure the firebase-preview protection rules first" in preview_job
assert "automatically creates an Environment" in docs
assert "Required reviewers:** OFF" in docs
assert "there is currently no separate human approval step" in docs
assert "FIREBASE_PREVIEW_ENVIRONMENT_READY=true" in docs
assert '"docs/**"' in runtime_workflow
assert "protected: false" in docs
assert "Known release blocker: routing JSON peak memory" in docs
assert "**not** remove the full-text/JSON-parse peak" in docs
assert "not yet the production graph loader" in docs

# Authentication-only path must use the already allowlisted workflow and never deploy.
assert re.search(
    r"verify_firebase_wif:\s+description:.*?\s+required: false\s+type: boolean\s+default: false",
    workflow,
    re.DOTALL,
), "WIF verification input must be Boolean and default false"
assert "if: ${{ github.event_name != 'workflow_dispatch' || (inputs.verify_firebase_wif != true && (inputs.build_device_package_only == true || inputs.deploy_firebase_preview == true)) }}" in workflow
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
assert "if: ${{ github.event_name == 'workflow_dispatch' && inputs.verify_firebase_wif == true }}" in workflow
assert "hosting:channel:deploy iphone-navi-preview" in workflow
assert "deploy_firebase_preview == true" in workflow

# The real-device plan must separate source/CI estimates from measured WebKit peak memory.
assert "77,303,759 bytes" in memory_validation
assert "1,944,862 nodes and 4,173,048 directed edges" in memory_validation
assert "not an observed heap saving" in memory_validation
assert "each source node object is set to `null` in `raw.nodes`" in memory_validation
assert "three consecutive cold/offline cycles" in memory_validation
assert "Without a Mac" in memory_validation
assert "not a substitute for peak-memory measurement" in memory_validation
assert "No PR merge" in memory_validation

print("Firebase Hosting WIF preview guardrails: PASS")
