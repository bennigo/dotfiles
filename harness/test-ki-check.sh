#!/usr/bin/env bash
# H-021 regression (pi-0028): the [C12/§9] KI boundary check must judge EFFECTIVE policy, not marker presence.
# Runs the exact §9 section extracted from check-harness-contract.sh against isolated fixtures (temp HOME for CC,
# temp PI_CODING_AGENT_DIR for Pi; npm/install are symlinked from the real agent dir so the REAL installed
# pi-permission-system decides). Never reads credentials, never calls Gmail.
set -uo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
real_agent="${PI_CODING_AGENT_DIR:-$HOME/.config/pi/agent}"
reg="$here/../mcp/servers.yaml"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
section="$tmp/ki.py"
awk '/^echo "\[C12\/§9\]/{f=1} f&&/^python3 -I/{g=1;next} g&&/^PY$/{exit} g' "$here/check-harness-contract.sh" > "$section"
[ -s "$section" ] || { echo "FAIL  could not extract the §9 section"; exit 1; }

pass=0; failn=0
# fixture <name> <python mutator over (cc_settings, pi_config, project_settings)>
fixture() {
  local d="$tmp/$1"; mkdir -p "$d/home/.claude" "$d/home/proj/.claude" "$d/agent/extensions/pi-permission-system"
  ln -s "$real_agent/npm" "$d/agent/npm"; ln -s "$real_agent/install" "$d/agent/install"
  python3 -I - "$d" "$HOME/.claude/settings.json" "$here/../pi/.config/pi/agent/extensions/pi-permission-system/config.json" "$2" <<'PY'
import json, sys
d, cc_src, pi_src, mut = sys.argv[1:5]
cc = json.load(open(cc_src)); pi = json.load(open(pi_src)); proj = {"permissions": {"allow": ["mcp__gdrive__search"]}}
exec(mut)
json.dump(cc, open(f"{d}/home/.claude/settings.json", "w"))
json.dump(proj, open(f"{d}/home/proj/.claude/settings.local.json", "w"))
json.dump(pi, open(f"{d}/agent/extensions/pi-permission-system/config.json", "w"), indent=1)
json.dump({"projects": {f"{d}/home/proj": {}}}, open(f"{d}/home/.claude.json", "w"))
PY
  echo "$d"
}
expect() {  # expect <name> <pass|fail> <grep pattern in output, or ''> <mutator> [env...]
  local name=$1 want=$2 pat=$3 mut=$4; shift 4
  local d; d=$(fixture "$name" "$mut")
  local o; o=$(env PI_CODING_AGENT_DIR="$d/agent" "$@" python3 -I "$section" "$reg" "$d/home" "$here" 2>&1); local rc=$?
  local got=pass; [ $rc -ne 0 ] && got=fail
  if [ "$got" = "$want" ] && { [ -z "$pat" ] || grep -qE "$pat" <<<"$o"; }; then
    echo "PASS  $name ($want)"; pass=$((pass + 1))
  else
    echo "FAIL  $name: wanted $want${pat:+ matching /$pat/}, got $got"; sed 's/^/        /' <<<"$o"; failn=$((failn + 1))
  fi
}

expect deployed-config   pass '' ''
expect pi-trailing-allow fail 'send_email → allow' \
  'm = pi["permission"]["mcp"]; del m["*"]; m["*"] = "allow"'
expect pi-path-shadowed  fail 'path_(read|write) ~/.gmail-mcp/probe.json → allow' \
  'pi["permission"]["path"]["~/.gmail-mcp/*"] = "allow"'
expect pi-gdrive-path-shadowed fail 'mcp-gdrive/credentials.json → allow' \
  'pi["permission"]["path"]["~/.config/mcp-gdrive/*"] = "allow"'
expect pi-proxy-only-gap fail 'proxy .*gmail_send_email.* → allow' \
  'del pi["permission"]["mcp"]["gmail_send_email"]'
expect pi-catchall-deny-reads-ok pass '' \
  'pi["permission"]["mcp"]["*"] = "deny"'
expect cc-missing-deny   fail 'CC: mcp__gmail__send_email not denied' \
  'cc["permissions"]["deny"].remove("mcp__gmail__send_email")'
expect cc-ask-dropped    fail 'CC: mcp__gmail__draft_email neither ask nor deny' \
  'cc["permissions"]["ask"].remove("mcp__gmail__draft_email")'
expect project-node-bypass fail 'bypass the gmail boundary' \
  'proj["permissions"]["allow"].append("Bash(NODE_PATH=/home/x/.config/mcp-gmail/server/node_modules node:*)")'
expect project-allows-write fail 'bypass the gmail boundary' \
  'proj["permissions"]["allow"].append("mcp__gmail__send_email")'
expect manager-unloadable fail 'cannot evaluate effective policy' '' PI_PERMISSION_PACKAGE=/nonexistent

echo "$pass passed, $failn failed"
[ "$failn" -eq 0 ]
