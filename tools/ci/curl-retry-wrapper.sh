#!/usr/bin/env bash
# Retry and resume only the large Geofabrik Kanto PBF transfer.
# Pin the "latest" redirect to one dated asset, then start a fresh curl process
# for each retry so --continue-at - recalculates the Range offset.
set -euo pipefail

real_curl="${REAL_CURL_PATH:-/usr/bin/curl}"
if [[ ! -x "$real_curl" ]]; then
  echo "Geofabrik curl wrapper: real curl executable not found: $real_curl" >&2
  exit 127
fi

is_geofabrik_pbf=0
is_head_request=0
source_url=""
for arg in "$@"; do
  case "$arg" in
    *kanto-latest.osm.pbf|*kanto-*.osm.pbf)
      is_geofabrik_pbf=1
      ;;
    --head|-I)
      is_head_request=1
      ;;
  esac
  case "$arg" in
    http://*kanto-*.osm.pbf|https://*kanto-*.osm.pbf)
      source_url="$arg"
      ;;
  esac
done

if [[ "$is_geofabrik_pbf" -eq 1 ]]; then
  transfer_options=(
    --connect-timeout 30
    --max-time 5400
  )

  # Strip shorter or built-in retry settings from the source command. Curl's
  # internal retry repeats its original Range offset; a fresh process is needed
  # after a partial response so --continue-at - can recalculate the next byte.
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

  # Metadata probes remain single-shot and do not create a resumable file.
  if [[ "$is_head_request" -eq 1 ]]; then
    exec "$real_curl" "${transfer_options[@]}" "${passthrough[@]}"
  fi

  # Geofabrik's "...latest" URLs redirect to a dated asset. Resolve that once
  # per download invocation and use the same target for every retry, avoiding
  # an accidental append from a different data release if "latest" changes.
  if [[ "$source_url" == *kanto-latest.osm.pbf ]]; then
    resolver_output="$("$real_curl" --fail --silent --show-error --location --head \
      --connect-timeout 30 --max-time 60 --write-out 'EFFECTIVE_URL:%{url_effective}' "$source_url")" || {
      echo "Geofabrik wrapper: could not resolve the Kanto latest URL to a dated asset" >&2
      exit 22
    }
    # --head writes response headers to stdout; extract only the write-out marker.
    resolved_url="${resolver_output##*EFFECTIVE_URL:}"
    if [[ "$resolved_url" == "$source_url" || "$resolved_url" != *kanto-*.osm.pbf ]]; then
      echo "Geofabrik wrapper: latest URL did not resolve to a stable dated PBF URL" >&2
      exit 22
    fi
    replaced=0
    for i in "${!passthrough[@]}"; do
      if [[ "${passthrough[$i]}" == "$source_url" ]]; then
        passthrough[$i]="$resolved_url"
        replaced=1
      fi
    done
    if [[ "$replaced" -ne 1 ]]; then
      echo "Geofabrik wrapper: could not replace latest URL in curl arguments" >&2
      exit 22
    fi
    echo "Geofabrik Kanto download pinned to dated asset URL: $resolved_url" >&2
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
\\n%{url_effective}' "$source_url")" || {
      echo "Geofabrik wrapper: could not resolve the Kanto latest URL to a dated asset" >&2
      exit 22
    }
    # --head writes response headers to stdout; the final line is curl's URL.
    resolved_url="${resolver_output##*
    if [[ "$resolved_url" == "$source_url" || "$resolved_url" != *kanto-*.osm.pbf ]]; then
      echo "Geofabrik wrapper: latest URL did not resolve to a stable dated PBF URL" >&2
      exit 22
    fi
    replaced=0
    for i in "${!passthrough[@]}"; do
      if [[ "${passthrough[$i]}" == "$source_url" ]]; then
        passthrough[$i]="$resolved_url"
        replaced=1
      fi
    done
    if [[ "$replaced" -ne 1 ]]; then
      echo "Geofabrik wrapper: could not replace latest URL in curl arguments" >&2
      exit 22
    fi
    echo "Geofabrik Kanto download pinned to dated asset URL: $resolved_url" >&2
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
\\n'}"
    if [[ "$resolved_url" == "$source_url" || "$resolved_url" != *kanto-*.osm.pbf ]]; then
      echo "Geofabrik wrapper: latest URL did not resolve to a stable dated PBF URL" >&2
      exit 22
    fi
    replaced=0
    for i in "${!passthrough[@]}"; do
      if [[ "${passthrough[$i]}" == "$source_url" ]]; then
        passthrough[$i]="$resolved_url"
        replaced=1
      fi
    done
    if [[ "$replaced" -ne 1 ]]; then
      echo "Geofabrik wrapper: could not replace latest URL in curl arguments" >&2
      exit 22
    fi
    echo "Geofabrik Kanto download pinned to dated asset URL: $resolved_url" >&2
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
