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
Ctrl+0                          # Nemotron 3.5 Bolt (Ollama, 32K ctx) — default local model, on-device
Ctrl+8 / Ctrl+9                 # Next / previous local model (extensions/local-models.ts)
/tier                           # Show the cost-aware tier ladder (see extensions/model-tiers.ts)
/locals                         # Local models: window, memory, speed and what each is for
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

A local model needs a small context to fit 8 GB of VRAM, and full Pi does not fit in one. Fixed
overhead before the first prompt, measured 2026-12-19 with `get_session_stats` over RPC:

| Launch | Tokens | Of a 32K window |
|---|---|---|
| Pi alone, no tools | 459 | 1% |
| `pi-local` (4 tools, nothing else loaded) | 1,378 | 4% |
| `pi-local --rules` (adds AGENTS.md + CLAUDE.md) | 11,209 | 34% |
| Full Pi | 26,345 | 80% |

In full Pi that leaves no room to answer (one word, then `stopReason: length`), and
auto-compaction cannot help: it only trims conversation.

### Three things decide whether a local model works in Pi

`pil` handles all three; each cost an hour to find.

1. **Ollama's real window.** A model with no Modelfile `num_ctx` runs at Ollama's default, 4096
   tokens here, whatever `ollama show` advertises. `pil --ctx MODEL [name]` makes a copy with
   `num_ctx 32768` (`PI_LOCAL_CTX=8` for 8K). Weights are shared, so it costs no disk.
2. **An entry in `models.json`.** Without one Pi assumes a 4096 window and no sampling defaults,
   and the model stops after a few tokens. `pil` registers a model with an explicit window on
   first launch, by copying the entry of `qwen3.5-32k:latest`. Nothing is written unless the file
   still parses.
3. **Pi's 4096-token safety margin** (pi-ai `simple-options.js`): the reply budget is
   `window − prompt − 4096`. A model registered with a 4096 window gets a one-token reply, which
   is what the `llama3.1:8b` entry does. `pil` refuses to register a window under 8K.

### Summarizing before the window fills

pi compacts once the context passes `window − reserveTokens` and keeps the last `keepRecentTokens`
verbatim. Its defaults (16,384 / 20,000) summarize nothing in a 32K window: at the 16K trigger every
message is still "recent", so the session runs on until the reply is cut short, and the reactive
compaction that follows keeps 20K and truncates again two turns later. Measured 2026-12-19: the
first `stopReason: length` came at 29.3K of context.

Each 32K local model therefore has an entry under `compaction.modelOverrides` in `settings.json`:
reserve 12,288, keep 6,144. pi then summarizes above 20,480 tokens and keeps the last 6,144. With
~4.8K-token turns that was every third turn, each compaction taking 5–8 s because Ollama still had
the context cached, and twelve turns went through with no truncated reply. The 9B model's summaries
follow pi's structured format, about 800 characters. `pil` writes the override when it registers a
model. Windows under 16K get none: they cannot carry a long task either way. Cloud models keep the
defaults.

### What is installed, measured on this GPU (2026-12-19, lean prompt, one tool call)

| Model | tok/s | In use | Notes |
|---|---|---|---|
| `nemotron-3.5-bolt-e4b-32k` | 41 | 3.8 GB, all GPU | **`pil` default.** Coding agent, SQL. No vision |
| `gemma-4-e4b-heretic-32k` | 44 | 3.3 GB, all GPU | Unrestricted; tool call still works |
| `qwen3.5-32k` | 28 | 7.3 GB, 16% on CPU | Reads images. A 16K copy is all-GPU but only 8% faster |
| `ornith-1.5-32k` | 28 | 7.3 GB, 16% on CPU | Agentic coding, reasoning, images |
| `robit/ornith-1.5-obliterated-32k` | 27 | 7.3 GB, 16% on CPU | Unrestricted |
| `mimo-v2.6-32k` | — | 7.3 GB, 16% on CPU | **Needs its thinking on.** With it off it calls `bash` just to say "ok". Its entry is `reasoning: true`: `pil mimo-v2.6-32k --thinking low` |
| `granite4.2-8k` | 33 | 6.6 GB, all GPU | 32K needs 11 GB, so it gets 8K (about a 3K reply budget) |
| `llama3.1-8k` | 32 | 5.3 GB, all GPU | 8K window: chat and small tasks |

- `pil --list` tabulates tools, thinking, window and registration for every installed model. A
  `*` window is Ollama's 4096 default.
- A model that declares no tool support cannot drive the agent loop (Ollama answers `400 … does
  not support tools`); `pil` starts it chat only. `PI_LOCAL_TOOLS= pil <model>` forces chat only.
- While a 7 GB model is still resident, Ollama can squeeze the next model's context instead of
  evicting it, and the first prompt fails. `pil` stops other loaded chat models before launching.
- `extensions/local-models.ts`: `Ctrl+8` / `Ctrl+9` cycle the local models that are ready (chat,
  a real window, registered). `/locals` prints window, memory, speed and use for each, read from
  the "Model Inventory" table in `ollama/README.md`, so there is one copy of that documentation.
  `Ctrl+0` / `/local` (model-tiers) is the default local model. `pil` loads this extension too;
  it costs no context (measured: 1,380 tokens with and without).
- `mode-router.ts` treats `--model ollama/…` as a manual pick (it used to restore a cloud model
  over it). Its local list holds only registered models with a real window.
- `fallback-worker` still names `ollama/llama3.1:8b`, whose 4096 entry gives a one-token reply,
  and a subagent carries the full Pi prompt besides. No local model on this GPU can serve that
  lane; local work belongs in `pil`.
- Without extensions there is no permission system, so Pi prompts before `bash`, `edit` and
  `write`.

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
