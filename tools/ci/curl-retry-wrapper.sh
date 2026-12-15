#!/usr/bin/env bash
# Retry and resume only the large Geofabrik Kanto PBF transfer.
set -euo pipefail

real_curl="${REAL_CURL_PATH:-/usr/bin/curl}"
if [[ ! -x "$real_curl" ]]; then
  echo "Geofabrik curl wrapper: real curl executable not found: $real_curl" >&2
  exit 127
fi

is_geofabrik_pbf=0
is_head_request=0
for arg in "$@"; do
  case "$arg" in
    *kanto-latest.osm.pbf|*kanto-*.osm.pbf)
      is_geofabrik_pbf=1
      ;;
    --head|-I)
      is_head_request=1
      ;;
  esac
done

if [[ "$is_geofabrik_pbf" -eq 1 ]]; then
  retry_options=(
    --retry 4
    --retry-all-errors
    --retry-delay 5
    --connect-timeout 30
    --max-time 5400
  )
  # The PBF is written to a file by build_chiba.sh. Resume that file after
  # a transient failure instead of downloading hundreds of MB from zero.
  if [[ "$is_head_request" -eq 0 ]]; then
    retry_options+=(--continue-at -)
  fi
  exec "$real_curl" "$@" "${retry_options[@]}"
fi

exec "$real_curl" "$@"
