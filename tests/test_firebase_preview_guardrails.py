#!/usr/bin/env python3
"""Static safety checks for the Firebase Hosting preview workflow."""

from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[1]
workflow = (ROOT / ".github/workflows/deploy-chiba.yml").read_text(encoding="utf-8")
firebase = json.loads((ROOT / "firebase.json").read_text(encoding="utf-8"))
firebaserc = json.loads((ROOT / ".firebaserc").read_text(encoding="utf-8"))

assert firebase["hosting"]["public"] == "_site"
assert firebaserc["projects"]["default"] == "iphone-navi"

# Manual dispatch is opt-in and defaults to no Firebase deployment.
assert re.search(
    r"workflow_dispatch:\s+inputs:\s+deploy_firebase_preview:\s+"
    r"description:.*?\s+required: false\s+type: boolean\s+default: false",
    workflow,
    re.DOTALL,
), "Preview input must be Boolean and default to false"

branch = "docs/firebase-hosting-iphone-only-setup-20261210"
secret = "FIREBASE_SERVICE_ACCOUNT_IPHONE_NAVI"
action_sha = "500ac625ca2dd40cbd15f7659af953801858032a"
preview_condition = (
    "github.event_name == 'workflow_dispatch' && "
    "inputs.deploy_firebase_preview == true && "
    f"github.ref == 'refs/heads/{branch}'"
)

assert f'GITHUB_REF" != "refs/heads/{branch}"' in workflow
assert secret in workflow
assert f"uses: FirebaseExtended/action-hosting-deploy@{action_sha}" in workflow
assert "channelId: iphone-navi-preview" in workflow
assert "expires: 3d" in workflow
assert "disableComment: true" in workflow
assert "repoToken:" not in workflow
assert f"if: {preview_condition}" in workflow
assert "channelId: live" not in workflow

# The old Pages path must stay push-to-main only in this integration branch.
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

print("Firebase Hosting preview guardrails: PASS")
