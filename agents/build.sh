#!/usr/bin/env bash
# H-012 / contract C11: copy agents/shared-rules.md into both global instruction files
# between <!-- shared:begin --> / <!-- shared:end --> markers.
#
#   build.sh            dry run: print a unified diff per target, write nothing (exit 0 = no changes, 3 = changes pending)
#   build.sh --apply    write the block into each target's repo source
#
# Writes only the repo sources, never the deployed paths. Refuses to run if a deployed path does not resolve
# (readlink -f) to its source: a regular file there means the stow link is gone and an edit would never reach the harness.
# Missing markers: the block is inserted after the file's first H1 line, so the hard rules load first.
# Overrides for tests: SHARED_RULES, TARGETS ("src=deployed;src=deployed").
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
dot=$(cd "$here/.." && pwd)
rules="${SHARED_RULES:-$here/shared-rules.md}"
default_targets="$dot/claude-private/.claude/CLAUDE.md=$HOME/.claude/CLAUDE.md;$dot/pi/.config/pi/agent/AGENTS.md=$HOME/.config/pi/agent/AGENTS.md"
targets="${TARGETS:-$default_targets}"

apply=0
case "${1:-}" in
  --apply) apply=1 ;;
  ""|--dry-run) ;;
  *) echo "usage: $0 [--dry-run|--apply]" >&2; exit 2 ;;
esac

[ -f "$rules" ] || { echo "build.sh: missing $rules" >&2; exit 1; }

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
pending=0; errors=0
IFS=';' read -ra pairs <<< "$targets"
for pair in "${pairs[@]}"; do
  src=${pair%%=*}; dep=${pair#*=}
  if [ ! -f "$src" ]; then echo "ERROR  $src: source missing" >&2; errors=$((errors + 1)); continue; fi
  if [ "$(readlink -f "$dep")" != "$(readlink -f "$src")" ]; then
    echo "ERROR  $dep does not resolve to $src (stow link missing?): refusing" >&2; errors=$((errors + 1)); continue
  fi
  out="$tmp/$(basename "$src").$RANDOM"
  python3 -I - "$src" "$rules" "$out" <<'PY'
import re, sys
src, rules, out = sys.argv[1:4]
text = open(src, encoding="utf-8").read()
body = open(rules, encoding="utf-8").read().strip("\n")
block = f"<!-- shared:begin -->\n{body}\n<!-- shared:end -->"
pat = re.compile(r"<!-- shared:begin -->.*?<!-- shared:end -->", re.S)
n = len(pat.findall(text))
if n > 1:
    sys.exit(f"ERROR  {src}: {n} shared blocks (expected at most 1)")
if n == 1:
    new = pat.sub(lambda _m: block, text)
else:
    m = re.search(r"^# .*\n", text, re.M)
    pos = m.end() if m else 0
    new = text[:pos] + "\n" + block + "\n" + text[pos:]
open(out, "w", encoding="utf-8").write(new)
PY
  if cmp -s "$src" "$out"; then echo "ok     $src (block up to date)"; continue; fi
  pending=$((pending + 1))
  if [ "$apply" = 1 ]; then
    cat "$out" > "$src"; echo "wrote  $src"
  else
    diff -u --label "$src" --label "$src (built)" "$src" "$out" || true
  fi
done

[ "$errors" -gt 0 ] && exit 1
[ "$apply" = 0 ] && [ "$pending" -gt 0 ] && { echo "dry run: $pending target(s) would change; rerun with --apply" >&2; exit 3; }
exit 0
