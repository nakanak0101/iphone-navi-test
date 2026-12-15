#!/usr/bin/env bash
# Retry and resume only the large Geofabrik Kanto PBF transfer.
# Each retry starts a fresh curl process so --continue-at - recalculates the
# Range offset from the current partial output file.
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
  transfer_options=(
    --connect-timeout 30
    --max-time 5400
  )

  # Strip shorter or built-in retry settings from the source command. Curl's
  # internal retry reuses its original resume offset; a new process is needed
  # after a partial response so --continue-at - can recalculate the Range.
  passthrough=()
  skip_next=0
  for arg in "$@"; do
    if [[ "$skip_next" -eq 1 ]]; then
      skip_next=0
      continue
    fi
    case "$arg" in
      --max-time|--retry|--retry-delay|--retry-max-time)
        skip_next=1
        ;;
      --max-time=*|--retry=*|--retry-delay=*|--retry-max-time=*|--retry-all-errors|--retry-connrefused)
        ;;
      *)
        passthrough+=("$arg")
        ;;
    esac
  done

  # Metadata probes are single-shot; they do not write a resumable file.
  if [[ "$is_head_request" -eq 1 ]]; then
    exec "$real_curl" "${transfer_options[@]}" "${passthrough[@]}"
  fi

  max_attempts=5
  attempt=1
  while (( attempt <= max_attempts )); do
    if "$real_curl" "${transfer_options[@]}" --continue-at - "${passthrough[@]}"; then
      exit 0
    else
      curl_status=$?
    fi

    if (( attempt >= max_attempts )); then
      echo "Geofabrik download failed after $attempt attempts (curl exit $curl_status)" >&2
      exit "$curl_status"
    fi

    echo "Geofabrik download attempt $attempt failed (curl exit $curl_status); retrying in 5 seconds with a fresh resume offset" >&2
    sleep 5
    attempt=$((attempt + 1))
  done
fi

exec "$real_curl" "$@"
