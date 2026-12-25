# harness — Claude Code ↔ Pi contract

- `HARNESS_CONTRACT.md` — rules both harnesses follow (C1–C14), binding since D-007 (2026-11-30).
- `check-harness-contract.sh` — read-only test of those rules; prints names and counts only; exit 1 on any FAIL.
- `test-memory-recall.mjs` — H-015 regression tests for excluding `MEMORY*.md` structure from discovery, recall and startup counts:
  ```bash
  node --experimental-strip-types --no-warnings --test harness/test-memory-recall.mjs
  ```
  Standalone, temporary HOME only. Loads the real reader and registered recall/startup handlers; only TypeBox schema builders are stubbed. Covers empty/index-only/mixed trees, pre-read exclusion, genuine metadata/fallback names, filters/counts and symlinked memory directories. `PI_BRIDGE_TS` selects a fixture source.
- `test-memory-lock.mjs` — H-020 regression tests against the actual Pi writer and `memory.sh`, using only a temporary HOME. Included in C6; also run directly:
  ```bash
  node --experimental-strip-types --no-warnings --test harness/test-memory-lock.mjs
  ```
  Requires Node with TypeScript stripping, Bash, and util-linux `flock`. Tests cover both contention directions, old/persistent lockfiles, timeout, errors, duplicate refusal, mixed writers, index integrity and parent-crash cleanup. `PI_BRIDGE_TS` / `MEMORY_SH` can select fixture writers.

- `test-ki-permissions.mjs` — H-025 policy/gate tests against the installed pi-permission-system, plus isolated H-021 checker fixtures:
  ```bash
  node --test harness/test-ki-permissions.mjs
  ```
  Standalone (not automatically included in the contract check). Requires the installed Pi/permission-system and Jiti plus Python/PyYAML. Tests the 13 Gmail writes under native/proxy names, read controls, lexical path normalization, credential-pattern denies, and deny-before-auto-approval. No Gmail requests or credential contents are read. `PI_PERMISSION_PACKAGE`, `PI_HOST_ENTRY` and `PI_PERMISSION_CONFIG` override test inputs.

- `ki-pi-effective.mjs` — used by the `[C12/§9]` check (H-021, pi-0028): evaluates Pi's **effective** policy for the KI write
  boundary with the real installed `PermissionManager` (last-match-wins across ordered rules and scopes: global, global-local,
  each known project with `.pi/`, every global/project agent). Fails closed (exit 2) if the manager cannot be loaded.
- `test-ki-check.sh` — H-021 regression for that check: runs the exact `[C12/§9]` section against isolated fixtures (deployed
  config passes; a trailing `"*": "allow"`, shadowed credential paths, a missing proxy-name deny, CC deny/ask gaps, project
  bypasses and an unloadable manager all fail). `./harness/test-ki-check.sh`
- `test-mode-router.mjs` — private mode in Pi's `mode-router.ts` must block, not fall back to a cloud model (pi-0038). Stubbed
  network, real handlers; `MODE_ROUTER_TS` selects another file:
  ```bash
  node --experimental-strip-types --no-warnings --test harness/test-mode-router.mjs
  ```
- `test-subagent-guards.mjs` — H-036: the permission system, safety net and protected paths must apply in foreground and
  background subagents. Real pi in a temporary HOME with a scripted local model; `GUARDS_TS` selects another file:
  ```bash
  node --test harness/test-subagent-guards.mjs
  ```
- `test-c2-check.sh` — H-033 regression for `[C2]`: runs the exact section against temp trees, including a trailing newline in
  the name and an unsearchable dir (pi-0035). `./harness/test-c2-check.sh`

Memory writers share a **persistent** `memory/.lock` inode. Never remove it or infer ownership from its age: the OS releases the advisory lock on descriptor closure. Pi uses a no-fork `flock` helper with a readiness handshake and releases it via stdin EOF. Missing `flock` fails closed. **Reload/restart every Pi session after installing H-020**; an old writer can still unlink the inode and break mutual exclusion.

Changes go through the vault exchange (`~/notes/bgovault/2.Areas/AI_Claude/harness-exchange/`):
proposal in a channel → user decision in `DECISIONS.md` → claim → apply → `applied H-###` with the commit.
`.stow-local-ignore` keeps this directory out of `~` when Ansible stows every package.
