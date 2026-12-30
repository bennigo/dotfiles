#!/bin/bash
# reapply-pi-patch.sh — re-apply the `!pass show` caching patch to pi's dist.
#
# Why: pi's auth resolution (resolveConfigValueOrThrow) calls the UNCACHED
# resolveConfigValueUncached(), so every API call re-runs `!pass show <key>`
# (spawn pass → gpg → gpg-agent decrypt). That keeps gpg-agent pinned at
# ~50% CPU on busy sessions. This patch points it at the cached
# resolveConfigValue() so the command runs once per process.
#
# Run after every `pi update`. Idempotent — safe to re-run.
set -euo pipefail

# Locate pi's install root (npm global, symlink-resolved)
PI_ROOT=""
for cand in \
  "$HOME/.local/share/npm-global/lib/node_modules/@earendil-works/pi-coding-agent" \
  "/usr/local/lib/node_modules/@earendil-works/pi-coding-agent" \
  "/usr/lib/node_modules/@earendil-works/pi-coding-agent"; do
  if [ -d "$cand/dist" ]; then PI_ROOT="$cand"; break; fi
done
if [ -z "$PI_ROOT" ]; then
  echo "ERROR: pi install root not found" >&2
  exit 1
fi
echo "pi root: $PI_ROOT"

python3 - "$PI_ROOT" <<'PY'
import sys, os
root = sys.argv[1]

# 1. Readable core module (SDK)
core = os.path.join(root, 'dist/core/resolve-config-value.js')
if os.path.exists(core):
    s = open(core).read()
    old = 'const resolvedValue = resolveConfigValueUncached(config, env);'
    new = 'const resolvedValue = resolveConfigValue(config, env);'
    if old in s:
        open(core, 'w').write(s.replace(old, new))
        print('core: patched')
    else:
        print('core: already patched (or internals changed)')
else:
    print('core: file missing — skipping')

# 2. Bundle chunk (what the CLI runs). Filename is a content hash, so find it
#    dynamically rather than hardcoding chunk-*.js.
chunks = os.path.join(root, 'dist/bundle/chunks')
patched = 0
if os.path.isdir(chunks):
    for fn in os.listdir(chunks):
        if not fn.endswith('.js'):
            continue
        p = os.path.join(chunks, fn)
        try:
            s = open(p, encoding='utf-8', errors='ignore').read()
        except OSError:
            continue
        old = 'resolveConfigValueOrThrow(config,description,env2){let resolvedValue=resolveConfigValueUncached(config,env2)'
        new = 'resolveConfigValueOrThrow(config,description,env2){let resolvedValue=resolveConfigValue(config,env2)'
        if old in s:
            open(p, 'w').write(s.replace(old, new))
            print(f'bundle: patched {fn}')
            patched += 1
    if patched == 0:
        print('bundle: pattern not found (already patched or pi internals changed)')
else:
    print('bundle: no chunks dir — skipping')

print('done — restart pi sessions to pick up the change')
PY
