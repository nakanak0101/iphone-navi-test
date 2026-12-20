#!/usr/bin/env bash
set -euo pipefail

# Run from a Codespace with gh authenticated via the built-in GITHUB_TOKEN.
# The token is used by gh directly; do not run gh auth login in Codespaces.
REPO="nakanak0101/iphone-navi-test"
RUN_ID="${1:-}"
ARTIFACT_NAME="${2:-}"

if [[ -z "$RUN_ID" || -z "$ARTIFACT_NAME" ]]; then
  echo "Usage: bash .devcontainer/start-preview.sh <run-id> <artifact-name>" >&2
  exit 2
fi
if [[ ! "$RUN_ID" =~ ^[0-9]+$ ]]; then
  echo "Invalid GitHub Actions run id." >&2
  exit 2
fi
if [[ ! "$ARTIFACT_NAME" =~ ^iphone-navi-preview-[0-9]+$ ]]; then
  echo "Artifact name must be iphone-navi-preview-<run-id>." >&2
  exit 2
fi

gh auth status >/dev/null 2>&1 || {
  echo "Codespaces GitHub token is unavailable to gh; check Codespaces token permissions." >&2
  exit 1
}
RUN_JSON="$(gh api "repos/$REPO/actions/runs/$RUN_ID")"
SOURCE_SHA="$(printf '%s' "$RUN_JSON" | jq -r '.head_sha')"
RUN_STATUS="$(printf '%s' "$RUN_JSON" | jq -r '.status')"
RUN_CONCLUSION="$(printf '%s' "$RUN_JSON" | jq -r '.conclusion')"
WORKFLOW_NAME="$(printf '%s' "$RUN_JSON" | jq -r '.name')"
if [[ "$WORKFLOW_NAME" != "iPhone NAVI private preview package" || "$RUN_STATUS" != "completed" || "$RUN_CONCLUSION" != "success" ]]; then
  echo "Run is not a successful completed private-preview workflow." >&2
  exit 1
fi

mkdir -p .tmp/previews/"$RUN_ID"
DEST=".tmp/previews/$RUN_ID"
if [[ ! -f "$DEST/build-info.json" ]]; then
  gh run download "$RUN_ID" --repo "$REPO" --name "$ARTIFACT_NAME" --dir "$DEST"
fi
test -s "$DEST/build-info.json"
test -s "$DEST/SHA256SUMS"
(
  cd "$DEST"
  sha256sum -c SHA256SUMS
)
META_SHA="$(jq -r '.sourceSha' "$DEST/build-info.json")"
META_RUN="$(jq -r '.workflowRunId' "$DEST/build-info.json")"
META_NAME="$(jq -r '.artifactName' "$DEST/build-info.json")"
test "$META_SHA" = "$SOURCE_SHA"
test "$META_RUN" = "$RUN_ID"
test "$META_NAME" = "$ARTIFACT_NAME"
test -s "$DEST/index.html"

echo "Verified source SHA: $META_SHA"
echo "Verified artifact: $ARTIFACT_NAME"
echo "Serving this immutable build on private Codespaces port 4173."
exec python3 -m http.server 4173 --bind 0.0.0.0 --directory "$DEST"
