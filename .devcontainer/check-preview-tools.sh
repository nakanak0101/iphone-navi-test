#!/usr/bin/env bash
set -euo pipefail
command -v gh >/dev/null || { echo "GitHub CLI (gh) is missing." >&2; exit 1; }
command -v python3 >/dev/null || { echo "python3 is missing." >&2; exit 1; }
echo "Preview prerequisites are ready."
echo "Run: bash .devcontainer/start-preview.sh"
