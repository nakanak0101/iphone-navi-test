#!/usr/bin/env bash
set -euo pipefail

REPO="nakanak0101/iphone-navi-test"
RUN_ID="50584649410"
ARTIFACT_NAME="iphone-navi-chiba-offline-package"
PREVIEW_DIR=".tmp/run165-preview"

if ! gh auth status >/dev/null 2>&1; then
  echo "GitHub CLI authentication is required."
  echo "Run: gh auth login -h github.com -p https -w"
  exit 1
fi

mkdir -p "$PREVIEW_DIR"
if [[ ! -s "$PREVIEW_DIR/index.html" ]]; then
  echo "Downloading the existing Run #165 artifact..."
  gh run download "$RUN_ID" --repo "$REPO" --name "$ARTIFACT_NAME" --dir "$PREVIEW_DIR"
fi

if [[ ! -s "$PREVIEW_DIR/index.html" ]]; then
  echo "index.html was not found in the downloaded artifact." >&2
  echo "Inspect the artifact layout before continuing; no Pages deployment was made."
  exit 1
fi

echo
echo "Serving Run #165 on private forwarded port 4173."
echo "Open the Codespaces Ports panel and select port 4173."
echo "Keep this terminal running while testing."
echo
exec python3 -m http.server 4173 --bind 0.0.0.0 --directory "$PREVIEW_DIR"
