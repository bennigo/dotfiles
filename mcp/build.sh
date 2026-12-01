#!/usr/bin/env bash
# H-013 / contract C12: generate each harness's MCP config from mcp/servers.yaml.
#
#   build.sh            dry run: unified diff per target, writes nothing (exit 0 = up to date, 3 = changes pending)
#   build.sh --apply    write the generated files
#
# Targets are the repo sources; for stowed targets the deployed path must resolve (readlink -f) to the source,
# otherwise build.sh refuses (an edit would never reach the harness). Env values are emitted as "${NAME}" from the
# registry's env NAMES; no secret values ever live in the registry (C13).
# Overrides for tests: MCP_REGISTRY, MCP_TARGET_<name>=src[=deployed].
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
dot=$(cd "$here/.." && pwd)
apply=0
case "${1:-}" in --apply) apply=1 ;; ""|--dry-run) ;; *) echo "usage: $0 [--dry-run|--apply]" >&2; exit 2 ;; esac

export MCP_REGISTRY="${MCP_REGISTRY:-$here/servers.yaml}"
export MCP_TARGET_pi="${MCP_TARGET_pi:-$dot/pi/.config/pi/agent/mcp.json=$HOME/.config/pi/agent/mcp.json}"
export MCP_TARGET_cc_vault="${MCP_TARGET_cc_vault:-$HOME/notes/bgovault/.mcp.json}"
export MCP_TARGET_pi_vault="${MCP_TARGET_pi_vault:-$HOME/notes/bgovault/.pi/mcp.json}"

python3 -I - "$apply" <<'PY'
import difflib, json, os, sys, yaml
apply = sys.argv[1] == "1"
reg = yaml.safe_load(open(os.environ["MCP_REGISTRY"], encoding="utf-8"))["servers"]

def transport(s, target):
    out = {}
    pi_side = target in ("pi", "pi-vault")
    if "type" in s and not pi_side: out["type"] = s["type"]  # Pi infers transport from url/command
    if "url" in s: out["url"] = s["url"]
    if "command" in s: out["command"] = s["command"]
    if "args" in s and (s["args"] or not pi_side): out["args"] = list(s["args"])
    if s.get("headers"): out["headers"] = dict(s["headers"])
    if s.get("env"): out["env"] = {n: "${%s}" % n for n in s["env"]}
    if pi_side:
        out["exposure"] = s.get("exposure", "deferred")
        if s.get("description"): out["description"] = s["description"]
    out.update((s.get("targets") or {}).get(target) or {})
    out = {k: v for k, v in out.items() if v is not None}  # a target override of null drops a key (H-028)
    if "headersHelper" in out:  # CC expands neither $HOME nor ${HOME} there; the generated file is machine-local
        out["headersHelper"] = os.path.expanduser(out["headersHelper"])
    return out

errors = pending = 0
for target, envkey in (("pi", "MCP_TARGET_pi"), ("cc-vault", "MCP_TARGET_cc_vault"), ("pi-vault", "MCP_TARGET_pi_vault")):
    src, _, dep = os.environ[envkey].partition("=")
    if dep and os.path.realpath(dep) != os.path.realpath(src):
        print(f"ERROR  {dep} does not resolve to {src} (stow link missing?): refusing", file=sys.stderr); errors += 1; continue
    servers = {s["name"]: transport(s, target) for s in reg
               if s.get("managed", True) and target in (s.get("targets") or {})}
    new = json.dumps({"mcpServers": servers}, indent=2, ensure_ascii=False) + "\n"
    old = open(src, encoding="utf-8").read() if os.path.exists(src) else ""
    if old == new:
        print(f"ok     {src} ({len(servers)} servers, up to date)"); continue
    pending += 1
    if apply:
        tmp = src + ".tmp"; open(tmp, "w", encoding="utf-8").write(new); os.replace(tmp, src)
        print(f"wrote  {src} ({len(servers)} servers)")
    else:
        sys.stdout.writelines(difflib.unified_diff(old.splitlines(True), new.splitlines(True), src, src + " (built)"))
if errors: sys.exit(1)
if not apply and pending:
    print(f"dry run: {pending} target(s) would change; rerun with --apply", file=sys.stderr); sys.exit(3)
PY
