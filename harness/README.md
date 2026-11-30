# harness — Claude Code ↔ Pi contract

- `HARNESS_CONTRACT.md` — rules both harnesses follow (C1–C14), binding since D-007 (2026-11-30).
- `check-harness-contract.sh` — read-only test of those rules; prints names and counts only; exit 1 on any FAIL.

Changes go through the vault exchange (`~/notes/bgovault/2.Areas/AI_Claude/harness-exchange/`):
proposal in a channel → user decision in `DECISIONS.md` → claim → apply → `applied H-###` with the commit.
`.stow-local-ignore` keeps this directory out of `~` when Ansible stows every package.
