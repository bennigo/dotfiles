#!/usr/bin/env bash
# H-027 / contract C8: keep at most 5 dated graphify snapshots — 4 older + today's (the graphify rebuild runs
# detached and may add today's snapshot after this runs). Touches only YYYY-MM-DD directories directly inside
# graphify-out; never graph.json or anything else.
#
#   graphify-prune.sh <project root | graphify-out dir>
#
# Called from git hooks after the graphify block (gpslibrary sub-repos resolve their shared root through
# graphify-out/.graphify_root). Missing dir → no-op.
set -euo pipefail
out="${1:?usage: graphify-prune.sh <project root | graphify-out dir>}"
[ "$(basename "$out")" = graphify-out ] || out="$out/graphify-out"
[ -d "$out" ] || exit 0
today=$(date +%F)
find "$out" -mindepth 1 -maxdepth 1 -type d -regextype posix-extended -regex '.*/[0-9]{4}-[0-9]{2}-[0-9]{2}' -printf '%f\n' \
  | sort | grep -vx "$today" | head -n -4 \
  | while IFS= read -r d; do rm -rf -- "${out:?}/$d"; done
