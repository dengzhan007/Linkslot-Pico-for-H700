#!/usr/bin/env bash
set -euo pipefail
: "${GITHUB_OUTPUT:?GitHub Actions output file is required}"
event="${GITHUB_EVENT_NAME:-push}"
base="${GITHUB_PR_BASE_SHA:-}"
if [[ -z "$base" ]]; then base="${GITHUB_EVENT_BEFORE:-}"; fi

run_checks=true
reason="fail-closed: no usable base commit"
if [[ "$event" == "workflow_dispatch" ]]; then
  reason="manual dispatch always runs checks"
elif [[ -n "$base" && ! "$base" =~ ^0+$ ]] && git cat-file -e "${base}^{commit}" 2>/dev/null; then
  if changed_paths="$(git diff --name-only "${base}...${GITHUB_SHA}")"; then
    run_checks=false
    if [[ -n "$changed_paths" ]]; then
      while IFS= read -r path; do
        [[ -n "$path" ]] || continue
        case "$path" in
          docs/*|*/docs/*|*.md|*.mdx|*.rst|*.adoc) ;;
          *) run_checks=true; reason="non-documentation change: $path"; break ;;
        esac
      done <<< "$changed_paths"
      [[ "$run_checks" == "true" ]] || reason="documentation-only change"
    else
      reason="no changed paths"
    fi
  else
    run_checks=true
    reason="git diff failed; run checks fail-closed"
  fi
fi
printf 'run_checks=%s\n' "$run_checks" >> "$GITHUB_OUTPUT"
printf 'CI change gate: run_checks=%s (%s)\n' "$run_checks" "$reason"
