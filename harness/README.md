# harness — Claude Code ↔ Pi contract

- `HARNESS_CONTRACT.md` — rules both harnesses follow (C1–C14), binding since D-007 (2026-11-30).
- `check-harness-contract.sh` — read-only test of those rules; prints names and counts only; exit 1 on any FAIL.
- `test-memory-lock.mjs` — H-020 regression tests against the actual Pi writer and `memory.sh`, using only a temporary HOME. Included in C6; also run directly:
  ```bash
  node --experimental-strip-types --no-warnings --test harness/test-memory-lock.mjs
  ```
  Requires Node with TypeScript stripping, Bash, and util-linux `flock`. Tests cover both contention directions, old/persistent lockfiles, timeout, errors, duplicate refusal, mixed writers, index integrity and parent-crash cleanup. `PI_BRIDGE_TS` / `MEMORY_SH` can select fixture writers.

Memory writers share a **persistent** `memory/.lock` inode. Never remove it or infer ownership from its age: the OS releases the advisory lock on descriptor closure. Pi uses a no-fork `flock` helper with a readiness handshake and releases it via stdin EOF. Missing `flock` fails closed. **Reload/restart every Pi session after installing H-020**; an old writer can still unlink the inode and break mutual exclusion.

Changes go through the vault exchange (`~/notes/bgovault/2.Areas/AI_Claude/harness-exchange/`):
proposal in a channel → user decision in `DECISIONS.md` → claim → apply → `applied H-###` with the commit.
`.stow-local-ignore` keeps this directory out of `~` when Ansible stows every package.
