#!/usr/bin/env bash
# H-028 / C13: Claude Code MCP `headersHelper`. Prints {"<header>": "<first line of a pass entry>"} on stdout, which only
# Claude Code reads (it runs this when connecting). CC sends `headers` values verbatim, so a `!pass show` header reaches
# the server as literal text; Pi native resolves `!command` itself and does not use this.
#
#   pass-headers.sh <header-name> <pass-path>
#
# The secret goes through stdin (never argv, so it never shows in `ps`) and is never written to disk. Fails closed (exit 1,
# nothing on stdout) when the entry is empty or pass/gpg is locked.
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: $0 <header-name> <pass-path>" >&2; exit 2; }
v=$(pass show "$2" 2>/dev/null | head -1) || v=
[ -n "$v" ] || { echo "pass-headers: no value for the requested pass entry" >&2; exit 1; }
python3 -I -c 'import json, sys; print(json.dumps({sys.argv[1]: sys.stdin.read().rstrip("\n")}))' "$1" <<<"$v"
unset v
