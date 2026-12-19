# Pi Coding Agent Configuration

Minimal, customizable terminal AI coding agent — "primitives, not features" alternative
to Claude Code / Crush. Installed via npm (`@earendil-works/pi-coding-agent`), config
deployed via stow.

## ⛔ Credential Security — Hard Rule

**NEVER expose passwords, API keys, tokens, or connection strings with embedded credentials in:**
- Tool arguments visible to the model
- Bash commands sent to the model
- File writes or edits
- Session exports or shared sessions

**Always:**
- Pass credentials via environment variables (`PGPASSWORD`, `DATABASE_URL`, etc.)
- Use `!pass show <key>` shell-command format in `auth.json` (already configured)
- Use `.pgpass` or env vars for postgres — never inline passwords in `psql -c` or connection URLs in visible arguments
- Redact credentials from any output before returning to the model

**Why:** Pi sessions are stored as JSONL and can be exported/shared. A single leaked credential
in a tool call argument or bash command becomes a persistent secret in the session file.

## Philosophy vs Crush / Claude Code

| | Claude Code | Crush | Pi |
|--|--|--|--|
| **Approach** | Sealed product | Sealed multi-provider TUI | Bring-your-own primitives |
| **MCP** | Native | Full parity | **None** (intentional) |
| **Extensibility** | Plugins/skills | Limited | Extensions (TS) + Skills + Packages |
| **Sessions** | Linear | Linear | **Tree-structured with branching** |
| **Claude Pro/Max OAuth** | Native | Via Copilot proxy | **Native `/login`** |

## XDG Compliance

Pi defaults to `~/.pi/agent/` which is non-XDG. We override via `PI_CODING_AGENT_DIR`
and `PI_CODING_AGENT_SESSION_DIR` env vars in `zsh/exports.zsh` (terminals) and
`pi/.config/environment.d/pi.conf` (everything else: Sway shortcuts, herdr, Neovim, timers; read at login).
Change both together:

| Concern | Default | Our override |
|---------|---------|--------------|
| Config | `~/.pi/agent/` | `~/.config/pi/agent/` |
| Sessions | inside config | `~/.local/share/pi/sessions/` |

## Provider Setup

Credentials are stored in `auth.json` (gitignored, not stow-managed — runtime file).
Pi resolves keys from `auth.json` before falling back to environment variables.

| Provider | Auth | Key source |
|----------|------|-------------|
| **Anthropic (Claude Pro/Max)** | OAuth via `/login` | token stored by pi in auth.json |
| **DeepSeek** | API key | `!pass show tokens/deepseek_api_key` in auth.json |
| **Kimi Code (subscription)** | API key | `!pass show tokens/kimi_code_api_key` in auth.json (provider `kimi-coding`). Needs `compat.supportsDeveloperRole:false` or Kimi 400s on the `developer` role. |
| **GitHub Copilot** | OAuth via `/login` | token stored by pi in auth.json |
| **OpenAI Codex (ChatGPT Team/Business seat)** | OAuth via `/login openai-codex` | token stored by pi in auth.json (provider `openai-codex`) — see note below |
| Anthropic API | API key | `ANTHROPIC_API_KEY` (env or auth.json) |
| OpenAI | API key | `OPENAI_API_KEY` |
| Google Gemini | API key | `GEMINI_API_KEY` |
| Groq | API key | `GROQ_API_KEY` |
| OpenRouter | API key | `OPENROUTER_API_KEY` |
| xAI Grok | API key | `XAI_API_KEY` |
| Cerebras | API key | `CEREBRAS_API_KEY` |
| Bedrock | AWS creds | `AWS_*` |
| Ollama (local) | none | none |

For custom/exotic providers, add entries to `models.json` (also symlinked via stow).

### ChatGPT Subscription vs OpenAI API Key

These are **two different products with separate billing**, and only one of them comes with a
work ChatGPT seat:

| | Provider ID | Auth | What it is |
|---|---|---|---|
| ChatGPT seat (Team/Business) | `openai-codex` | OAuth via `/login openai-codex` | Codex included with the seat; **no** API credits |
| OpenAI API platform | `openai` | `OPENAI_API_KEY` / `/login openai` | Pay-per-token, billed separately |

A ChatGPT Team/Business subscription does **not** include OpenAI API access — API usage is a
separate purchase on the API platform. So for a work ChatGPT seat the correct path is
`/login openai-codex`, not an API key.

**Use `Browser login`, not `Device code login`.** `/login openai-codex` offers two methods:

| Method | When |
|---|---|
| **Browser login (default)** | Use this. Opens the browser, signs in, and pi catches the localhost callback. |
| Device code login (headless) | Only if the browser callback cannot reach pi. **Admin-gated:** a managed Business/Enterprise workspace can disable it, and the page then returns *"Please contact your workspace admin to enable device code authentication."* |

If a sign-in page's input won't accept typing, remember the keystrokes may be going to the
terminal — check `swaymsg -t get_tree` for the focused window before debugging the page, and
click directly into the field to focus it.

- Default model: `openai-codex/gpt-6.3-astra` (272K ctx), **Ctrl+1** (`/std`).
- Longer context: `openai-codex/gpt-6.1-sol` (500K ctx), **Ctrl+7** (`/codex`).
- Check seat allowance with `/usage` (from `@narumitw/pi-usage`), which reports Codex plan usage
  once a same-account `openai-codex` login exists.
- **Catalog listing ≠ entitlement.** Pi lists 9 `openai-codex` models, but a seat may not unlock
  all of them. The failure mode is a server-side 4xx on the request, not a registry miss — so a
  successful model switch proves nothing. Verify with a one-line prompt.
- `openai-codex` counts as a **subscription** provider in `model-tiers.ts`, so a seat 402/429
  trips the same automatic DeepSeek-Flash fallback as Copilot and Kimi.
- The seat is **employer-managed** (admins control Codex access and seat type) — check your org's
  policy before using it for non-work tasks.

Do not add a `models` array for `openai`/`openai-codex` in `models.json`: Pi's built-in catalog
is inherited, and redefining a provider's models drops its `compat` and context metadata.

### Credential Resolution

Pi supports three key formats in `auth.json`:

```json
{
  "deepseek": {
    "type": "api_key",
    "key": "!pass show tokens/deepseek_api_key"
  }
}
```

| Format | Example | Notes |
|--------|---------|-------|
| Shell command | `"!pass show tokens/deepseek_api_key"` | **Preferred.** Runs on-demand, cached for session lifetime. Works regardless of how pi is launched (terminal, neovim, desktop). |
| Env var reference | `"DEEPSEEK_API_KEY"` | Fragile — only works if the variable is already set in the process environment. Fails from neovim/desktop-launched pi where `load-mcp-credentials` preexec hook never fires. |
| Literal value | `"sk-e07b91..."` | Plaintext — simple but avoid if you have `pass` set up. |

**Why `!pass` instead of env vars:** The `exports.zsh` preexec hook loads credentials
only when `pi`/`crush`/`claude` commands are typed at a shell prompt. When pi is
launched by neovim (`Snacks.terminal("pi", ...)`) or another non-shell context, the
environment variables are absent and `auth.json` env-var references resolve to empty
strings → 401. Shell-command keys in `auth.json` are independent of the process
environment and work from any launch context.

Pi's key resolution order: `--api-key` flag → `auth.json` → env var → `models.json`.

## Shared Context

Pi auto-walks `CLAUDE.md` (or `AGENTS.md`) from:
1. `~/.config/pi/agent/AGENTS.md` (global, not present by default)
2. Parent directories (walking up from cwd)
3. Current directory

This is the **same hub-and-spoke pattern** that Claude Code and Crush use — no
duplication; existing `CLAUDE.md` hierarchy works as-is.

## Usage

```bash
pi                              # Interactive TUI (default: openai-codex/gpt-6.3-astra)
pi --provider anthropic         # Override provider
pi -p "explain this file"       # Print mode (non-interactive)
pi --continue                   # Resume last session
pi --resume                     # Select session from picker
pi --mode json                  # JSON event stream output
pi config                       # TUI to enable/disable package resources
pi install npm:@foo/pi-tools    # Install a package
pi list                         # List installed extensions
# In TUI:
/login                          # OAuth for Claude Pro/Max etc.
/model     or Ctrl+L            # Switch model mid-session
Ctrl+P                          # Cycle favorite models
Ctrl+1                          # GPT-6.3 Astra (openai-codex, 272K ctx) — session default
Ctrl+2                          # DeepSeek V4.1 Flash (cheap paid) — alternative default
Ctrl+3                          # DeepSeek V4 Pro (paid) — special occasions
Ctrl+4                          # GLM-5.3-Highspeed (z.ai, $0) — strong reasoning
Ctrl+5                          # Kimi K2.8 1M (subscription, $0) — biggest context
Ctrl+6                          # GLM-5.4 flagship (z.ai Coding Plan) — when Flash isn't enough
Ctrl+7                          # GPT-6.1 Sol (openai-codex, work ChatGPT seat, $0) — 500K ctx
/tier                           # Show the cost-aware tier ladder (see extensions/model-tiers.ts)
/quota                          # Copilot quota fallback state; /quota restore|clear
                                #   (auto-switches to DeepSeek Flash on Copilot 402/429)
/tree                           # Navigate session branch tree
/export                         # Export session to HTML
/share                          # Upload session to GitHub gist
/reload                         # Reload customizations in-place
Enter                           # Send steering message (interrupts tools)
Alt+Enter                       # Send follow-up (waits for agent)
```

## Local Models (`pi-local`, alias `pil`)

A local model needs a small context to fit 8 GB of VRAM (`qwen3.5-32k`: `num_ctx 32768`), and
full Pi does not fit in one. Fixed overhead before the first prompt, measured 2026-12-19 with
`get_session_stats` over RPC:

| Launch | Tokens | Of a 32K window |
|---|---|---|
| Pi alone, no tools | 459 | 1% |
| `pi-local` (4 tools, nothing else loaded) | 1,378 | 4% |
| `pi-local --rules` (adds AGENTS.md + CLAUDE.md) | 11,209 | 34% |
| Full Pi | 26,345 | 80% |

- **Symptom in full Pi:** one word, then `stopReason: length`. Auto-compaction cannot help:
  it only trims conversation, and the overhead is all system prompt and tool schemas.
- **`compaction.reserveTokens`** (default 16,384): Pi compacts once the context passes
  `window − reserve`, i.e. at 16K on a 32K model, so `pi-local` gets ~15K of conversation
  before the first summary. No CLI flag or env var: settings.json only (user or project).
- **`mode-router.ts`** used to "restore" a cloud model over one chosen on the command line,
  because Pi fires no `model_select` for `--model`. It now treats `--model ollama/…` as a manual
  pick. A session that merely *ended* on a local model still returns to cloud when resumed.
- A model's `contextWindow` in `models.json` only tells Pi when to compact. The real window is
  Ollama's `num_ctx` (Modelfile), so use a variant with an explicit `num_ctx`.
- `qwen3.5` thinks by default while `models.json` marks it `reasoning: false`; `pi-local` passes
  `--thinking off`. Without extensions there is no permission system, so Pi prompts before
  `bash`, `edit` and `write`.

- **Models without tool support** (`dolphin-llama3:8b`, `deepseek-coder-v2:16b`, `moondream`) cannot drive the
  agent loop: Ollama answers `400 … does not support tools`. `pi-local` reads the capability from `ollama show`
  and starts them chat only; `pil --list` tabulates tools, thinking and window for every installed model.
  Declared support is no guarantee (`qwen2.5-coder`, `granite` call tools badly): `PI_LOCAL_TOOLS= pil <model>`
  forces chat only.
- A window smaller than the 16K reserve is fine: three turns on an 8K model ran with no compaction. But
  `models.json` must agree with the real window. `dolphin-llama3:8b` is 8192 in Ollama and 32768 in
  `models.json`, so Pi lets the context run to 16K while Ollama silently drops the oldest tokens past 8K.

Options: `pi-local --help`. Script listed in `local_bin/CLAUDE.md`.

## Terminal title → herdr tab name

`extensions/tab-title.ts` (auto-discovered, no `settings.json` entry) sets the terminal title to
`π - <topic>`: the session name (`/name`) if set, else the session's first prompt (first line,
48 chars). `herdr-tab-namer` (local_bin) turns that into tab labels like `3. pi·<topic>`, the
same way Claude Code's own topic title gives `claude·<topic>`. Running pi sessions pick it up
after `/reload`. Use `/name` when the first prompt is a poor description of the work.

## Built-in Tools

`read`, `bash`, `edit`, `write` (on by default); `grep`, `find`, `ls` (read-only, off by default).

## Config Location

| File | Managed by | Purpose |
|------|-----------|---------|
| `settings.json` | stow | Default provider/model (openai-codex/gpt-6.3-astra), skills, thinking level |
| `models.json` | stow | Custom provider definitions (kimi-coding subscription, kimi-cn PAYG, deepseek, ollama, google, openrouter, zai) |
| `auth.json` | **runtime** (gitignored) | API keys and OAuth tokens |
| `sessions/` | **runtime** (gitignored) | Session JSONL files |

- Source: `.dotfiles/pi/.config/pi/agent/`
- Deployed: `~/.config/pi/agent/` (stow symlink, via `PI_CODING_AGENT_DIR`)
- Sessions: `~/.local/share/pi/sessions/` (via `PI_CODING_AGENT_SESSION_DIR`)
- Global binary: `~/.local/share/npm-global/bin/pi`

`auth.json` is the only file here that contains secrets — it's excluded from stow
and git via `.gitignore`. Keys are fetched from `pass` on-demand via the `!pass show`
shell-command format (see [Credential Resolution](#credential-resolution)).

## Install / Update

```bash
npm install -g @earendil-works/pi-coding-agent       # initial install
pi update self                                       # update pi itself
pi update                                            # update installed extensions
```

## Skills

**Shared skill system** — Pi and Claude Code read skills from the same directory:

```
~/.claude/skills/          ← Single source of truth (47 skills)
├── vault-health/SKILL.md
├── jot/SKILL.md
├── floorit/SKILL.md
├── ...35 more...
└── excalidraw-skill/SKILL.md
```

| Agent | How it reads | Config |
|-------|-------------|--------|
| **Pi** | `settings.json` → `"skills": ["~/.claude/skills"]` | Auto-discover at startup |
| **Claude Code** | Auto-discovers `~/.claude/skills/*/SKILL.md` natively | None needed |

**Creating new skills** — create a directory in `~/.claude/skills/<name>/` with `SKILL.md` containing proper frontmatter (`name:` must match directory). Both agents pick it up on next start, no config changes required.

**Invoking skills in pi**: `/skill:name` (requires `enableSkillCommands: true` in settings.json, already set).

**Origin**: 39 of these were converted from Claude Code slash commands (`~/.claude/commands/`) on 2026-05-13. The originals still exist and work as `/command` invocations in Claude Code.

## MCP in Pi

Pi ships native MCP support since 0.99.0 (2026-09), with **deferred exposure** —
tools load on demand via tool search, so MCP costs no standing context. (The pi
author reversed the earlier "no MCP" stance once MCP gained lazy discovery;
pi 0.99.0 changelog: "today's MCP is not the MCP of the past.")

Current pi config (`~/.config/pi/agent/mcp.json`, 3 servers, all deferred — **generated** from `~/.dotfiles/mcp/servers.yaml` by `mcp/build.sh`; never hand-edit):
- `deepwiki` — repo documentation lookup
- `chrome-devtools` — browser automation/debugging (renamed from `chrome_devtools`, H-013)
- `firecrawl` — web scraping

Where a CLI or built-in exists (pg tools for the postgres DBs, `web_search`,
Firecrawl via `.scripts/firecrawl.py`), prefer it: CLI/built-ins measured ~2.1×
cheaper in tokens than MCP equivalents, and pay context cost only on use.

## Cross-References

- **Shared skills**: `~/.claude/skills/` (also documented in `claude-code/CLAUDE.md`)

- **Crush config**: `crush/CLAUDE.md` (other multi-provider TUI)
- **Claude Code MCP config**: `claude-code/CLAUDE.md`
- **Shell env vars**: `zsh/.config/zsh/exports.zsh`

---

*Last reviewed: 2026-11-29*
