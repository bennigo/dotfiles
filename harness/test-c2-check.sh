#!/usr/bin/env bash
# H-033 regression (pi-0035): C2 must fail unless it is certain that a hash-suffixed dir holds no memory.
# Runs the exact C2 section extracted from check-harness-contract.sh against temp trees. CHECK_SH selects another script.
set -uo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
tmp=$(mktemp -d); trap 'chmod -R u+rwx "$tmp"; rm -rf "$tmp"' EXIT
[ "$(id -u)" -ne 0 ] || { echo "FAIL  run as a normal user (root ignores the mode 0600 case)"; exit 1; }
section="$tmp/c2.sh"
awk '/^# ── C2:/{f=1} /^# ── C3/{exit} f' "${CHECK_SH:-$here/check-harness-contract.sh}" > "$section"
[ -s "$section" ] || { echo "FAIL  could not extract the C2 section"; exit 1; }

n=0; failn=0
judge() { # <want> <description> <projects root>
  local got
  got=$(bash -c 'set -uo pipefail
    pass() { echo PASS; }; fail() { echo FAIL; }; warn() { echo WARN; }; detail() { :; }
    PROJECTS=$1; source "$2"' _ "$3" "$section" 2>/dev/null | grep -xE 'PASS|WARN|FAIL' | paste -sd+)
  if [ "$got" = "$1" ]; then echo "PASS  $2"; else echo "FAIL  $2 (want $1, got ${got:-nothing})"; failn=$((failn + 1)); fi
}
t() { # <want> <description> <dir name> [setup, run with $d = the dir]
  n=$((n + 1)); local r="$tmp/$n" d; d="$r/$3"; mkdir -p "$d"; eval "${4:-:}"; judge "$1" "$2" "$r"
}
H=-demo.0123456789abcdef
t PASS      "canonical dir with memory"           -demo 'mkdir "$d/memory"'
t WARN+PASS "hash dir without memory"             "$H"
t FAIL      "hash dir with memory dir"            "$H" 'mkdir "$d/memory"; touch "$d/memory/example.md"'
t FAIL      "hash dir with memory file"           "$H" 'touch "$d/memory"'
t FAIL      "hash dir with dangling memory link"  "$H" 'ln -s /nonexistent "$d/memory"'
t FAIL      "trailing newline, with memory"       "$H"$'\n' 'mkdir "$d/memory"; touch "$d/memory/example.md"'
t FAIL      "trailing newline, without memory"    "$H"$'\n'
t FAIL      "mode 0600, with memory"              "$H" 'mkdir "$d/memory"; touch "$d/memory/example.md"; chmod 600 "$d"'
t FAIL      "uppercase hex"                       -demo.0123456789ABCDEF
t FAIL      "15 hex digits"                       -demo.0123456789abcde
t FAIL      "non-ASCII prefix"                    -toppstöð.0123456789abcdef
t FAIL      "underscore"                          -a_b
mkdir "$tmp/empty"; judge PASS "empty projects root" "$tmp/empty"
judge FAIL "missing projects root" "$tmp/missing"
[ "$failn" -eq 0 ] && echo "RESULT: PASS" || { echo "RESULT: FAIL ($failn)"; exit 1; }
