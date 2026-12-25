#!/usr/bin/env bash
# check-harness-contract.sh — verify the Claude Code ↔ Pi harness contract (HARNESS_CONTRACT.md).
# Read-only: it only creates throwaway dirs under mktemp for the encoder test and removes them.
# Exit 0 = all PASS (WARN allowed), 1 = at least one FAIL.
# Never prints memory *contents*: only names, counts and line/byte sizes.
set -uo pipefail

PROJECTS="${HOME}/.claude/projects"
MEMORY_SH="${HOME}/.claude/skills/memory/scripts/memory.sh"
BRIDGE_TS="${PI_BRIDGE_TS:-${HOME}/.config/pi/agent/extensions/bgo-toolkit/memory-bridge.ts}"
GRAPHIFY_DIRS=("${HOME}/notes/bgovault/graphify-out" "${HOME}/work/projects/gpslibrary/graphify-out")
KEEP_SNAPSHOTS=5
VERBOSE="${VERBOSE:-0}"

fails=0
pass() { printf '  PASS  %s\n' "$1"; }
fail() { printf '  FAIL  %s\n' "$1"; fails=$((fails + 1)); }
warn() { printf '  WARN  %s\n' "$1"; }
detail() { [ "$VERBOSE" = 1 ] && printf '        %s\n' "$@"; return 0; }

canon() { python3 -I -c 'import re,sys; print(re.sub(r"[^A-Za-z0-9-]", "-", sys.argv[1]))' "$1"; }

# ── C1: encoder parity ────────────────────────────────────────────────
echo "[C1] encoder parity (canonical = Claude Code: every char outside [A-Za-z0-9-] -> '-')"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cases=("plain" "dot.files" "under_score" "toppstöðin" "mix .a_b-c")
bridge_js="$tmp/enc.mts"
if [ -f "$BRIDGE_TS" ]; then
  # Extract encodeCwd() from the extension and strip TS type annotations.
  python3 -I - "$BRIDGE_TS" "$bridge_js" <<'PY'
import re, sys
src = open(sys.argv[1], encoding="utf-8").read()
m = re.search(r"function encodeCwd\([^)]*\)[^{]*\{.*?\n\}", src, re.S)
fn = m.group(0) if m else "function encodeCwd(cwd){ throw new Error('encodeCwd not found') }"
fn = re.sub(r"\(cwd:\s*string\)\s*:\s*string", "(cwd)", fn)
open(sys.argv[2], "w", encoding="utf-8").write(fn + "\nconsole.log(encodeCwd(process.argv[2]));\n")
PY
fi
for c in "${cases[@]}"; do
  d="$tmp/$c"; mkdir -p "$d"
  want=$(canon "$d")
  got_sh=$(cd "$d" && MEMORY_DIR_OVERRIDE= bash "$MEMORY_SH" path 2>/dev/null | sed -E 's|^.*/\.claude/projects/||; s|/memory/?$||')
  if [ -f "$bridge_js" ]; then got_ts=$(node "$bridge_js" "$d" 2>/dev/null); else got_ts="<bridge not found>"; fi
  [ "$got_sh" = "$want" ] && pass "memory.sh      '$c'" || { fail "memory.sh      '$c'"; detail "want $want" "got  $got_sh"; }
  [ "$got_ts" = "$want" ] && pass "memory-bridge  '$c'" || { fail "memory-bridge  '$c'"; detail "want $want" "got  $got_ts"; }
done

# ── C2: no foreign project trees ──────────────────────────────────────
echo "[C2] no non-canonical dirs in ~/.claude/projects"
# Claude Code itself creates <canonical>.<16 lowercase hex> dirs for connector downloads. When lstat proves there is no
# memory inside, nothing is hidden from the other harness: warn only (H-033). Any other lookup error fails.
# Python, not find|grep: names are compared whole, so an embedded newline cannot hide a dir (pi-0035).
if c2_out=$(python3 -I - "$PROJECTS" <<'PY'
import os, re, sys
def show(s): return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in s)
def memory_state(path):
    mem = os.path.join(path, "memory")
    try: os.lstat(mem)
    except FileNotFoundError: return None
    except OSError as e: return f"memory not checkable: {e.strerror}"
    try: return f"{sum(f.endswith('.md') for f in os.listdir(mem))} memory files"
    except OSError as e: return f"memory not readable: {e.strerror}"
with os.scandir(sys.argv[1]) as it:
    dirs = sorted((e for e in it if e.is_dir(follow_symlinks=False)), key=lambda e: e.name)
for e in dirs:
    if re.fullmatch(r"-[A-Za-z0-9-]*", e.name): continue
    state = memory_state(e.path)
    own = state is None and re.fullmatch(r"-[A-Za-z0-9-]*\.[0-9a-f]{16}", e.name)
    print("own" if own else "foreign", f"{show(e.name)} ({state or '0 memory files'})", sep="\t")
PY
); then
  own_n=$(grep -c '^own' <<<"$c2_out" || true); foreign_n=$(grep -c '^foreign' <<<"$c2_out" || true)
  [ "$own_n" -eq 0 ] || warn "$own_n Claude Code hash-suffixed dirs without memory (harmless)"
  if [ "$foreign_n" -eq 0 ]; then pass "no foreign project dirs"
  else fail "$foreign_n non-canonical dirs"; while IFS= read -r l; do detail "$l"; done < <(sed -n 's/^foreign\t//p' <<<"$c2_out"); fi
else fail "could not list $PROJECTS"; fi

# ── C3/C4/C5: index + schema per memory dir ───────────────────────────
echo "[C3-C5] memory index and entry schema (canonical dirs only)"
python3 -I - "$PROJECTS" "$VERBOSE" <<'PY'
import os, re, sys
root, verbose = sys.argv[1], sys.argv[2] == "1"
fails = 0
def out(kind, msg):
    global fails
    if kind == "FAIL": fails += 1
    print(f"  {kind:<5} {msg}")
for d in sorted(os.listdir(root)):
    if not re.fullmatch(r"-[A-Za-z0-9-]*", d): continue
    mem = os.path.join(root, d, "memory")
    if not os.path.isdir(mem): continue
    entries = [f for f in os.listdir(mem) if f.endswith(".md") and f != "MEMORY.md"]
    if not entries: continue
    idx_path = os.path.join(mem, "MEMORY.md")
    idx = open(idx_path, encoding="utf-8").read() if os.path.exists(idx_path) else ""
    # Indexed = linked from MEMORY.md, or from a topic file MEMORY.md links to (one level, per contract C4).
    link_re = r"\]\(([^)#\s]+\.md)\)"
    linked = set(os.path.basename(l) for l in re.findall(link_re, idx))
    for topic in list(linked):
        tp = os.path.join(mem, topic)
        if os.path.isfile(tp):
            linked |= set(os.path.basename(l) for l in re.findall(link_re, open(tp, encoding="utf-8", errors="replace").read()))
    # D-011: topic files (MEMORY-*.md linked from MEMORY.md) are index structure, not entries.
    direct = set(os.path.basename(l) for l in re.findall(link_re, idx))
    entries = [f for f in entries if not (f.startswith("MEMORY-") and f in direct)]
    if not entries: continue
    unindexed = [f for f in entries if f not in linked]
    lines, size = idx.count("\n"), len(idx.encode())
    bad_fm = legacy = 0
    for f in entries:
        head = open(os.path.join(mem, f), encoding="utf-8", errors="replace").read(1500)
        fm = re.match(r"---\n(.*?)\n---", head, re.S)
        # Tolerant read: top-level `type:` or nested `metadata: type:`; strict write form is a WARN.
        ok = fm and re.search(r"^name:", fm.group(1), re.M) and re.search(r"^description:", fm.group(1), re.M) \
             and re.search(r"^\s*type:", fm.group(1), re.M)
        bad_fm += 0 if ok else 1
        legacy += 1 if ok and not re.search(r"^metadata:\s*\n(\s+\w+:.*\n)*?\s+type:", fm.group(1) + "\n", re.M) else 0
    tag = f"{d} ({len(entries)} entries)"
    if not idx: out("FAIL", f"[C3] {tag}: no MEMORY.md")
    elif unindexed: out("FAIL", f"[C3] {tag}: {len(unindexed)} unindexed")
    else: out("PASS", f"[C3] {tag}: all indexed")
    if idx and (lines > 200 or size > 25_000): out("FAIL", f"[C4] {tag}: MEMORY.md {lines} lines / {size} B > 200 / 25KB")
    elif idx and lines > 180: out("WARN", f"[C4] {tag}: MEMORY.md {lines} lines (> 180)")
    if bad_fm: out("FAIL", f"[C5] {tag}: {bad_fm} entries missing name/description/type (or no frontmatter)")
    if legacy: out("WARN", f"[C5] {tag}: {legacy} entries use legacy top-level type: (readable; writers should emit metadata.type)")
sys.exit(1 if fails else 0)
PY
[ $? -eq 0 ] || fails=$((fails + 1))

# ── C6: real writers, isolated HOME (H-019 / H-020) ──────────────────
# A smoke save missed incompatible lock protocols. Test both contention directions,
# timeout, duplicate/index safety and crash cleanup; persistent .lock is intentional.
echo "[C6] concurrent-write safety (real Pi + memory.sh writers in a temp HOME)"
c6test="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/test-memory-lock.mjs"
if PI_BRIDGE_TS="$BRIDGE_TS" MEMORY_SH="$MEMORY_SH" \
    node --experimental-strip-types --no-warnings --test "$c6test" > "$tmp/c6.log" 2>&1; then
  pass "memory writers: bidirectional flock, timeout, crash cleanup, duplicates and index safety"
else
  fail "memory writer behavioural tests failed (requires node type stripping and flock)"
  while IFS= read -r line; do detail "$line"; done < <(grep '^not ok ' "$tmp/c6.log" || true)
fi

# ── C7: command/skill duplicates ──────────────────────────────────────
echo "[C7] no ~/.claude/commands duplicating a skill"
dups=0
for c in "$HOME"/.claude/commands/*.md; do
  [ -e "$c" ] || continue
  n=$(basename "$c" .md); [ -d "$HOME/.claude/skills/$n" ] && dups=$((dups + 1))
done
[ "$dups" -eq 0 ] && pass "no duplicates" || fail "$dups commands duplicate a same-name skill"

# ── C8: graphify retention ────────────────────────────────────────────
echo "[C8] graphify snapshots <= $KEEP_SNAPSHOTS per graphify-out"
for g in "${GRAPHIFY_DIRS[@]}"; do
  [ -d "$g" ] || continue
  n=$(find "$g" -mindepth 1 -maxdepth 1 -type d -regextype posix-extended -regex '.*/[0-9]{4}-[0-9]{2}-[0-9]{2}' | wc -l)
  [ "$n" -le "$KEEP_SNAPSHOTS" ] && pass "$g: $n snapshots" || fail "$g: $n snapshots ($(du -sh "$g" | cut -f1))"
done

# ── C9: doc drift (warn only) ─────────────────────────────────────────
echo "[C9] doc counts (warn only)"
actual=$(find -L "$HOME/.claude/skills" -mindepth 2 -maxdepth 2 -name SKILL.md | wc -l)
for doc in "$HOME/.dotfiles/pi/CLAUDE.md" "$HOME/.dotfiles/claude-code/CLAUDE.md" "$HOME/.config/pi/agent/AGENTS.md"; do
  [ -f "$doc" ] || continue
  for n in $(grep -oE '\(?[0-9]+ (of [0-9]+ )?skills' "$doc" | grep -oE '[0-9]+' | sort -u); do
    [ "$n" -gt 5 ] && [ "$n" != "$actual" ] && warn "$(basename "$(dirname "$doc")")/$(basename "$doc") says $n skills, actual $actual"
  done
done

# ── C10: one instruction source per directory ─────────────────────────
echo "[C10] no dir with a CLAUDE.md and an AGENTS.md that differ"
c10=0
while IFS= read -r a; do
  d=$(dirname "$a"); c="$d/CLAUDE.md"
  [ -e "$c" ] || continue
  # Allowed: same file (symlink), identical content, or CLAUDE.md importing it (first line "@AGENTS.md").
  if [ "$(readlink -f "$a")" != "$(readlink -f "$c")" ] && ! cmp -s "$a" "$c" && [ "$(head -n1 "$c")" != "@AGENTS.md" ]; then
    c10=$((c10 + 1)); detail "$d"
  fi
done < <({ find -L "$HOME/.dotfiles" -maxdepth 4 -name AGENTS.md -not -path '*/node_modules/*' -not -path '*/.git/*'
           find -L "$HOME/notes/bgovault" -maxdepth 2 -name AGENTS.md
           find -L "$HOME/work/projects" "$HOME/personal" -maxdepth 4 -name AGENTS.md -not -path '*/node_modules/*'
           ls "$HOME/.claude/AGENTS.md" 2>/dev/null; } 2>/dev/null | sort -u)
[ "$c10" -eq 0 ] && pass "no conflicting pairs" || fail "$c10 dirs hold diverging CLAUDE.md + AGENTS.md"

# ── C11: shared rules block identical in both global files ────────────
echo "[C11] shared-rules block identical in both global instruction files"
block() { sed -n '/<!-- shared:begin -->/,/<!-- shared:end -->/p' "$1" 2>/dev/null; }
g_cc="$HOME/.claude/CLAUDE.md"; g_pi="$HOME/.config/pi/agent/AGENTS.md"
b_cc=$(block "$g_cc"); b_pi=$(block "$g_pi")
if [ -z "$b_cc" ] || [ -z "$b_pi" ]; then fail "shared block not adopted (markers missing in $([ -z "$b_cc" ] && echo CC)$([ -z "$b_cc" ] && [ -z "$b_pi" ] && echo ' + ')$([ -z "$b_pi" ] && echo Pi) global)"
elif [ "$b_cc" = "$b_pi" ]; then pass "blocks identical ($(printf '%s\n' "$b_cc" | wc -l) lines)"
else fail "blocks differ"; fi

# ── C12/C13: MCP registry and secrets ─────────────────────────────────
echo "[C12] MCP registry is the single source; names consistent"
REG="$HOME/.dotfiles/mcp/servers.yaml"
python3 -I - "$REG" "$HOME" <<'PY'
import json, os, re, sys
reg_path, home = sys.argv[1], sys.argv[2]
cfgs = {"pi": f"{home}/.config/pi/agent/mcp.json",
        "cc(vault)": f"{home}/notes/bgovault/.mcp.json", "cc(dotfiles)": f"{home}/.dotfiles/claude-code/.mcp.json",
        "cc(~/.mcp.json)": f"{home}/.mcp.json", "pi(vault)": f"{home}/notes/bgovault/.pi/mcp.json"}
names = {}
for label, p in cfgs.items():
    try: d = json.load(open(p))
    except Exception: continue
    for n in (d.get("mcpServers") or d.get("servers") or {}): names.setdefault(n, set()).add(label)
try:
    cj = json.load(open(f"{home}/.claude.json"))
    for proj, v in (cj.get("projects") or {}).items():
        for n in (v.get("mcpServers") or {}): names.setdefault(n, set()).add("cc(~/.claude.json project)")
except Exception: pass
fails = 0
norm = {}
for n in names: norm.setdefault(n.replace("_", "-").lower(), set()).add(n)
variants = {k: v for k, v in norm.items() if len(v) > 1}
for k, v in sorted(variants.items()):
    print(f"  FAIL  name variants for one server: {sorted(v)}"); fails += 1
# D-023: a server served to both harnesses must give identical tool names. Pi maps '-' to '_', CC keeps '-',
# so such a name must be [A-Za-z0-9_] only.
for n, labels in sorted(names.items()):
    in_cc = any(l.startswith("cc(") for l in labels); in_pi = any(l.startswith("pi") for l in labels)
    if in_cc and in_pi and "-" in n:
        print(f"  FAIL  {n}: served to CC and Pi with '-' -> tool names differ (mcp__{n}__ vs mcp__{n.replace('-', '_')}__); use '_' (D-023)"); fails += 1
if not os.path.exists(reg_path):
    print(f"  FAIL  no registry at {reg_path} ({len(names)} server names across {len(cfgs)+1} configs)"); fails += 1
else:
    reg = set(re.findall(r"^\s*-?\s*name:\s*([A-Za-z0-9_-]+)", open(reg_path).read(), re.M))
    missing = sorted(n for n in names if n not in reg)
    if missing: print(f"  FAIL  {len(missing)} configured servers not in registry: {missing}"); fails += 1
    else: print(f"  PASS  all {len(names)} configured servers are in the registry")
sys.exit(1 if fails else 0)
PY
[ $? -eq 0 ] || fails=$((fails + 1))

# §9 KI boundary (H-021/H-025, D-021): every registry server with account: ki + writes: true lists write_tools.
# CC: global settings deny write_tools.deny and deny-or-ask write_tools.ask (CC precedence is deny > ask > allow across
#     scopes, so presence is effective); no CC project may allow them or a node bypass.
# Pi: EFFECTIVE policy via the real installed PermissionManager (harness/ki-pi-effective.mjs), because Pi resolves
#     last-match-wins across ordered rules and scopes (pi-0028: a trailing "*": "allow" shadowed every deny while a
#     raw-key check passed). Evaluated: global + global-local, each CC-known project with a .pi/ dir (project +
#     project-local), and every global/project agent's frontmatter. Not evaluated: per-session approvals.
#     Pi must deny all write tools (it auto-approves ask) under native and proxy names, and both credential paths.
echo "[C12/§9] KI write boundary enforced in both harnesses"
python3 -I - "$REG" "$HOME" "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" <<'PY'
import glob, json, os, re, sys, yaml
reg_path, home, harness_dir = sys.argv[1], sys.argv[2], sys.argv[3]
if not os.path.exists(reg_path): print("  SKIP  no registry"); sys.exit(0)
servers = [s for s in yaml.safe_load(open(reg_path))["servers"] if s.get("account") == "ki" and s.get("writes") is True]
def load(p):
    try: return json.load(open(p))
    except Exception: return {}
cc = load(f"{home}/.claude/settings.json").get("permissions", {})
import subprocess
fails = 0
def bad(msg):
    global fails; print(f"  FAIL  {msg}"); fails += 1
for s in servers:
    n, wt = s["name"], s.get("write_tools") or {}
    if not (wt.get("deny") or wt.get("ask")): bad(f"{n}: account ki + writes true but no write_tools in registry"); continue
    pi_n = re.sub(r"[^A-Za-z0-9_]", "_", n)  # Pi tool names map non-[A-Za-z0-9_] to _
    for t in wt.get("deny", []):
        if f"mcp__{n}__{t}" not in cc.get("deny", []): bad(f"CC: mcp__{n}__{t} not denied")
    for t in wt.get("ask", []):
        k = f"mcp__{n}__{t}"
        if k not in cc.get("ask", []) and k not in cc.get("deny", []): bad(f"CC: {k} neither ask nor deny")
    tools = wt.get("deny", []) + wt.get("ask", [])
    projects = [p for p in (load(f"{home}/.claude.json").get("projects") or {}) if os.path.isdir(f"{p}/.pi")]
    spec = {"tools": [f"mcp__{pi_n}__{t}" for t in tools], "proxy": [{"server": n, "tool": t} for t in tools],
            "paths": (["~/.gmail-mcp/probe.json", "~/.gmail-mcp/nested/probe.txt", "~/.config/mcp-gdrive/credentials.json",
                       "~/.config/mcp-gdrive/gcp-oauth.keys.json"] if n == "gmail" else []), "projects": projects}
    env = dict(os.environ, HOME=home)  # node's os.homedir() follows HOME, so ~ in rules and paths expands against the checked home
    env.setdefault("PI_CODING_AGENT_DIR", f"{home}/.config/pi/agent")
    r = subprocess.run(["node", f"{harness_dir}/ki-pi-effective.mjs", json.dumps(spec)], capture_output=True, text=True, env=env)
    try: res = json.loads(r.stdout)
    except Exception: res = {"ok": False, "error": (r.stderr or "no output").strip().splitlines()[-1][:160]}
    if res.get("error"): bad(f"Pi: cannot evaluate effective policy (fail closed): {res['error']}")
    elif not res.get("ok"):
        bad(f"Pi: {len(res['failures'])} {n} targets not effectively denied across {len(res['scopes'])} scopes (H-025), e.g. {res['failures'][0]}")
    else: print(f"  ok    Pi: {n}: {len(tools)} tools x native+3 proxy names + {len(spec['paths'])} cred paths denied in {len(res['scopes'])} scopes")
    # no project-level allow of a write tool or a node bypass using the server's install
    projects = list((load(f"{home}/.claude.json").get("projects") or {}).keys())
    for f in (g for p in projects for g in glob.glob(f"{p}/.claude/settings*.json")):
        allow = (load(f).get("permissions") or {}).get("allow") or []
        hits = [a for a in allow if any(a in (f"mcp__{n}__{t}", f"mcp__{n}__*", f"mcp__{n}") for t in wt.get("deny", []) + wt.get("ask", []))
                or re.search(rf"NODE_PATH=\S*mcp-{re.escape(n)}\b", a)]
        if hits: bad(f"{f.replace(home, '~')}: {len(hits)} allow rule(s) bypass the {n} boundary")
if not fails: print(f"  PASS  {len(servers)} KI write server(s): CC deny/ask + Pi deny + no project bypass")
sys.exit(1 if fails else 0)
PY
[ $? -eq 0 ] || fails=$((fails + 1))

echo "[C13] no literal tokens in MCP configs (counts only, values never printed)"
tok='(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|xox[abp]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{30,}|BSA[A-Za-z0-9_-]{20,}|fc-[A-Za-z0-9]{20,}|"[A-Za-z0-9_-]{40,}")'
c13=0
for f in "$HOME/.config/pi/agent/mcp.json" "$HOME/notes/bgovault/.mcp.json" "$HOME/.dotfiles/claude-code/.mcp.json" "$HOME/.mcp.json"; do
  [ -f "$f" ] || continue
  n=$(grep -oE "$tok" "$f" | wc -l); [ "$n" -gt 0 ] && { c13=$((c13 + n)); detail "$f: $n token-shaped strings"; }
done
n=$(jq -c '[.projects[]?.mcpServers // {}]' "$HOME/.claude.json" 2>/dev/null | grep -oE "$tok" | wc -l)
[ "$n" -gt 0 ] && { c13=$((c13 + n)); detail "~/.claude.json mcpServers: $n token-shaped strings"; }
[ "$c13" -eq 0 ] && pass "no token-shaped strings" || fail "$c13 token-shaped strings (run with VERBOSE=1 for file names)"

# ── C14: traceable changes (warn until adopted) ───────────────────────
echo "[C14] commits touching contracted files name an H-### id (warn only)"
since="2026-11-30"
for repo_paths in "$HOME/.dotfiles:pi/.config/pi/agent/extensions/bgo-toolkit/memory-bridge.ts mcp claude-code/.mcp.json pi/.config/pi/agent/AGENTS.md agents" \
                  "$HOME/.dotfiles/claude-private:.claude/skills/memory/scripts/memory.sh .claude/CLAUDE.md .claude/commands"; do
  repo=${repo_paths%%:*}; paths=${repo_paths#*:}
  # shellcheck disable=SC2086
  n=$(git -C "$repo" log --since="$since" --format='%s%n%b%x00' -- $paths 2>/dev/null | tr '\0' '\n' | awk 'BEGIN{RS="";c=0} !/H-[0-9]{3}/{c++} END{print c}')
  [ "${n:-0}" -gt 0 ] && warn "$(basename "$repo"): $n commits since $since without an H-### id"
done

echo
if [ "$fails" -eq 0 ]; then echo "RESULT: PASS"; exit 0; else echo "RESULT: FAIL ($fails failing checks/groups)"; exit 1; fi
