#!/usr/bin/env bash
set -euo pipefail
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT HUP INT TERM
git -C "$TMP" init -q
git -C "$TMP" config user.name "CI Gate Test"
git -C "$TMP" config user.email "ci-gate@example.invalid"
mkdir -p "$TMP/scripts" "$TMP/src" "$TMP/docs"
cp "$ROOT/scripts/ci-docs-only-gate.sh" "$TMP/scripts/"
printf 'int main(void) { return 0; }\n' > "$TMP/src/main.c"
git -C "$TMP" add src/main.c
git -C "$TMP" commit -qm base
BASE="$(git -C "$TMP" rev-parse HEAD)"
run_gate() {
  local event="$1" before="$2" output="$TMP/out"
  : > "$output"
  (
    cd "$TMP"
    GITHUB_OUTPUT="$output" GITHUB_EVENT_NAME="$event" GITHUB_EVENT_BEFORE="$before" \
      GITHUB_PR_BASE_SHA="" GITHUB_SHA="$(git rev-parse HEAD)" bash scripts/ci-docs-only-gate.sh
  )
  cat "$output"
}
printf '# Docs\n' > "$TMP/docs/only.md"
git -C "$TMP" add docs/only.md
git -C "$TMP" commit -qm docs
result="$(run_gate push "$BASE")"
grep -qx 'run_checks=false' <<< "$result"
printf 'int feature(void) { return 1; }\n' > "$TMP/src/feature.c"
git -C "$TMP" add src/feature.c
git -C "$TMP" commit -qm code
result="$(run_gate push "$BASE")"
grep -qx 'run_checks=true' <<< "$result"
result="$(run_gate workflow_dispatch "")"
grep -qx 'run_checks=true' <<< "$result"
result="$(run_gate push "")"
grep -qx 'run_checks=true' <<< "$result"
echo "Documentation-only CI gate tests passed."
