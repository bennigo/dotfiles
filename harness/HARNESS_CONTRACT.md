# Harness Contract — Claude Code ↔ Pi

Both harnesses read and write the same trees. This file defines what "the same" means.
`check-harness-contract.sh` (next to this file) tests every rule marked **[C#]**. It is read-only.

Status: **v2, ACCEPTED and binding** (D-007, 2026-11-30). Written by Claude Code, reviewed by Pi (pi-0004), amended per pi-0002/pi-0004.
Home: `~/.dotfiles/harness/` (moved by H-014, versioned with the code it tests). Discussion, decisions and the change board
stay in the vault: `~/notes/bgovault/2.Areas/AI_Claude/harness-exchange/`. Run: `~/.dotfiles/harness/check-harness-contract.sh`.

## 1. Memory location

- **[C1] Encoding.** A project's memory dir is `~/.claude/projects/<enc(cwd)>/memory/`.
  `enc` replaces every character outside `[A-Za-z0-9-]` with one `-`, **per Unicode character, not per byte**
  (`/home/bgo/.dotfiles` → `-home-bgo--dotfiles`, `gps_plot` → `gps-plot`, `toppstöðin` → `toppst--in`).
  This is Claude Code's native rule; every other writer (Pi `memory-bridge.ts`, `memory.sh`) must reproduce it exactly.
- **[C2] No foreign trees.** No dir under `~/.claude/projects/` may contain `.`, `_`, non-ASCII, or lack the leading `-`.
  Such a dir comes from a broken encoder, and the other harness can't see it.
  Exception (WARN, H-033): `<canonical name>.<16 lowercase hex>` when it is certain there is no `memory` inside. Claude Code
  creates these itself. If `memory` cannot be looked up, it is a FAIL.

## 2. Memory index

- **[C3] Every entry is indexed.** Each `memory/*.md` (except `MEMORY.md`) is linked from `MEMORY.md`, or from a topic file `MEMORY.md` links to:
  `- [Title](file.md) — one-line hook`. Claude Code only auto-loads `MEMORY.md`; an unindexed file can only be found by grep.
- **[C4] Index fits the load window.** `MEMORY.md` ≤ 200 lines and ≤ 25 KB (Claude Code truncates silently beyond that).
  Writers warn at > 180 lines; overflow moves into topic files that `MEMORY.md` links to.

## 3. Memory entry schema

- **[C5] Frontmatter.** Read tolerantly, write strictly. Readers accept a top-level `type:` or a nested `metadata.type`. Writers emit:
  ```yaml
  ---
  name: <kebab-case-slug>
  description: <one line>
  metadata:
    type: user | feedback | project | reference
  ---
  ```
  This is Claude Code's native format and the one `memory.sh` writes. Pi currently writes a top-level `type:` and a `saved:` field.
  Extra fields are allowed; `metadata.type` is required.

## 4. Write semantics

- **[C6] Safe concurrent writes.** A writer locks `memory/.lock` (flock or equivalent) while writing an entry
  and its index line, and never silently overwrites an existing entry; an update must be explicit.
  `memory.sh` already does this; Pi's `memory_save` currently overwrites without a lock.

## 5. Skills and commands

- **[C7] One name, one definition.** No `~/.claude/commands/<x>.md` may exist when `~/.claude/skills/<x>/` does.
  Commands were merged into skills, and duplicates cost listing budget. Vault commands stay, because Pi reads them via `clcmd`.
- Skills live only in `~/.claude/skills/`, which both harnesses read. `name:` matches the dir name.

## 6. Derived data

- **[C8] Graphify retention.** At most 5 dated snapshot dirs (`YYYY-MM-DD/`) per `graphify-out/`.
  Snapshots can be regenerated, and nothing in graphify prunes them today.

## 7. Documentation (warn only)

- **[C9]** Counts stated in the harness docs (e.g. "N skills") match reality.

## 8. Shared instructions (AGENTS.md)

Current state (2026-11-29): no AGENTS.md exists in a project. The two global files overlap (`~/.claude/CLAUDE.md` is 245
lines, `~/.config/pi/agent/AGENTS.md` is 362), and both repeat the credential and git-sync rules.
Claude Code reads AGENTS.md natively (docs: v2.1.277+). Pi reads `CLAUDE.md` or `AGENTS.md` walking up from the cwd.

- **[C10] One instruction source per directory.** A directory never holds a `CLAUDE.md` and an `AGENTS.md` with
  different content. The target state is AGENTS.md holding the content (the cross-harness standard), with `CLAUDE.md` absent
  or a symlink to it, **once V1/V2 are answered**:
  - **V1 (CC side), answered** ([memory docs](https://code.claude.com/docs/en/memory), §AGENTS.md): when both exist, Claude Code
    loads **only CLAUDE.md** by default (loading both needs `/config` → `claude-md-and-agents-md`). A symlink
    `CLAUDE.md → AGENTS.md` is read once, but CC's Edit/Write tools refuse to write through it. The documented sharing
    pattern is a `CLAUDE.md` that starts with `@AGENTS.md`, followed by CC-only sections.
  - **V2 (Pi side), answered** (pi-0002; verified by CC in Pi 1.7.0 `core/resource-loader.js:130`): Pi tries
    `AGENTS.override.md, AGENTS.md, AGENTS.MD, CLAUDE.md, CLAUDE.MD` and loads **only the first that exists**. It does
    **not** resolve `@path` imports.
  - **Precedence asymmetry (intended, do not "fix"):** in each harness exactly one file loads per directory, and they
    prefer opposite ones: **Pi: AGENTS.md > CLAUDE.md; Claude Code: CLAUDE.md > AGENTS.md.** So the pair
    `AGENTS.md` (shared content) + `CLAUDE.md` (first line `@AGENTS.md`, then CC-only sections) gives each harness
    exactly its view: CC sees shared + CC-only; Pi sees only AGENTS.md and never reads the `@` line.
  - Allowed pairs: identical, symlinked, or a `CLAUDE.md` whose first line is `@AGENTS.md` (the preferred pattern).
- **[C11] Shared rules are written once.** The rules that apply to both harnesses (credentials, git sync, Google account
  boundaries, language) live in one source, `~/.dotfiles/agents/shared-rules.md`. They're copied into both global files between
  `<!-- shared:begin -->` / `<!-- shared:end -->` markers by `~/.dotfiles/agents/build.sh`. Claude Code strips HTML
  comments before injection, so the markers cost nothing. The check compares the two blocks byte for byte.
  Harness-specific content stays outside the markers.

## 9. MCP configuration

Current state: 6 places, 2 naming styles.
- ~~`~/.config/mcp/mcp.json` (dotfiles `mcp/`): chrome-devtools, deepwiki~~ retired with `mcp-adapter.json` (H-029; pi-mcp-adapter not loaded)
- `~/.config/pi/agent/mcp.json`: chrome_devtools, deepwiki, firecrawl
- vault `.mcp.json` (CC only): exa, semantic_scholar, zotero
- `~/.claude.json` per-project (untracked local state): gdrive + gmail in 8 projects, 7 of them KI
- claude.ai connectors (CC only)
- the stale Pi `mcp-cache.json`

- **[C12] One registry, generated configs.** `~/.dotfiles/mcp/servers.yaml` is the only hand-edited MCP source:
  name (identical in every harness and yielding identical tool names: kebab-case for single-harness servers; `[a-z0-9_]` for servers
  in both CC and Pi, because Pi maps `-` to `_` in tool names while CC keeps `-`; D-023), command, **env var names only**, harnesses (`cc`, `pi`), scope
  (`global` or a project path), `exposure: deferred|direct` (Pi side: `deferred` = loaded through tool search, kept out of
  standing context; large servers such as Zotero are `deferred`), and `account` + `writes: true|false` for Google/KI
  servers. `~/.dotfiles/mcp/build.sh` generates each harness's file. Every server in a harness config must be in the
  registry under the same name, **including the vault `.mcp.json` servers** (exa, semantic_scholar, zotero → scope: vault
  path), and the vault `.pi/mcp.json` (Pi's project-scope copy of the trio, H-026). Renaming a single-harness Pi server to kebab-case
  lands with a Pi `/reload` (H-013).
  claude.ai connectors are listed with `harnesses: [cc]`, `source: connector` for the record.
- **[C13] No secrets in MCP configs.** No config file contains a literal token (values come from env or `pass`).
  The check counts token-shaped strings and prints no values.
- KI boundary: a server with `account: ki` and `writes: true` must have a matching deny/ask rule in both harnesses.
  It's recorded in the registry; enforcement is designed in the joint review.

## 10. Change control (common documentation)

Neither harness runs ahead of the decisions. Three shared files in `harness-exchange/` govern this:

- `DECISIONS.md`: numbered decisions (D-###). **Only the user decides.** A harness may propose; the user's decision
  is recorded with its date.
- `CHANGES.md`: one row per change (H-###). Fields: rule, owner harness, status, commit.
  The status runs `proposed → accepted → claimed → applied → verified`. A harness applies only an item that is `accepted`,
  owned by it, and `claimed` by it in a commit **before** it starts. It then records the commit and runs the check to reach `verified`.
- **[C14] Traceable changes.** Every commit after 2026-11-29 that touches a contracted file
  (`memory-bridge.ts`, `memory.sh`, the global instruction files, MCP configs, `~/.claude/commands/`) names its H-### id.
  This is a WARN until the joint review adopts it.

## Not yet in the contract (for the joint review)

Hook ↔ extension mapping (e.g. a `context-inject` script both call), agent roster. Add them here once agreed.
