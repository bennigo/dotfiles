# CLAUDE.md

Personal dotfiles repository for Sway-based Linux desktop environment.
Uses modular GNU Stow deployment and hub-and-spoke documentation.

## ⛔ Credential Security — Hard Rule (Pi + Claude Code)

**NEVER** expose passwords, API keys, tokens, or connection strings with embedded
credentials in tool arguments, bash commands, file writes, or session output.

- Postgres: use `PGPASSWORD` env var (never inline passwords in `psql` commands)
- API keys: use `auth.json` with `!pass show` shell-command format, or env vars
- Connection URLs: strip passwords before echoing to the model
- Sessions are stored as JSONL and can be exported/shared — one leaked credential
  becomes permanently embedded in the session file.

Pi extension at `pg.ts` enforces this automatically for postgres.

### ⛔ NEVER run these (they dump secrets into the session)

Hard-banned — no acceptable reason to run any of them:

- `env`, `printenv`, `export -p`, `set` — dump the whole environment. (An `env | grep "PI_"` once leaked 6 API keys, because `PI_` matches `*_API_KEY`.)
- **Any** `env | grep …` / `printenv | grep …` — grep patterns match secret var names by accident. Never grep the environment.
- `echo $ANY_API_KEY` / `echo $TOKEN` / `echo $*_KEY`.
- `pass show <path>` without piping through redaction, or printed to the terminal.
- `cat`/reading + echoing `auth.json`, `.env`, `~/.pgpass`, `credentials*`, `*.vault`, private keys, or session `.jsonl` files.
- `grep`/`sed`/`rg` over configs or shell history that prints matched lines without a redaction filter (`.zsh_history`, `models.json`, `.mcp.json`, dotfiles).

### ✅ Safe patterns when you must touch a secret

- **Check a var without printing it:** `[ -n "$FOO_API_KEY" ] && echo set || echo unset`, or print only length/prefix: `echo "len ${#FOO} prefix ${FOO:0:4}…"`.
- **Use a `pass` key for a live test** — load, use, `unset`, never echo:
  ```bash
  KEY=$(pass show tokens/foo_api_key | head -1)
  curl -s -o /dev/null -w '%{http_code}\n' https://api.example.com -H "Authorization: Bearer $KEY"
  unset KEY
  ```
- **Pipe anything that might surface a secret through a redactor:** `… | sed -E 's/(sk-|BSA|fc-|glm-|[A-Za-z0-9_-]{24,})/<REDACTED>/g'`.
- **Searching configs/history:** redact values — `grep … | sed -E 's/(=|: |show )("?)[A-Za-z0-9_.-]{16,}/\1\2<REDACTED>/g'`.
- **Finding where a key lives:** grep the *variable name* / *`pass` path* only — never the value.

**Rule of thumb:** if a command's output could contain a secret, either don't run it or pipe it through a redactor. When unsure, assume it will leak. Treat any `sk-…`, `BSA…`, `fc-…`, or long random string as radioactive.

## Documentation Architecture

This repo uses hierarchical CLAUDE.md organization — detailed context lives in subdirectory
files; this file is the routing table. See `~/.claude/CLAUDE.md` for the full context
architecture guidelines. Subdirectories with their own CLAUDE.md are marked with `📄` below.

## System Environment

- **Hardware**: ThinkPad P1 Gen 6, NVIDIA RTX 2000 Ada (8GB VRAM)
- **OS**: Linux (Ubuntu 26.04 LTS "Resolute Ringtail"), kernel 6.17.0-22-generic, x86_64
- **Desktop**: Sway (Wayland) + Waybar + Rofi + Mako + Kitty/Foot
- **Package managers**: apt, snap, flatpak

## Directory Structure

```
.dotfiles/
├── sway/           # Sway compositor — see sway/.config/sway/CLAUDE.md 📄
├── waybar/         # Status bar with custom modules — see waybar/CLAUDE.md 📄
├── neovim/         # LazyVim-based IDE (75+ plugins) — see neovim/.config/nvim/CLAUDE.md 📄
├── tmux/           # Multiplexer — RETIRED on laptops; agent_server only 📄
├── local_bin/      # Custom executable scripts (~28 scripts) — see local_bin/CLAUDE.md 📄
├── system/         # System configs, hardware, installation — see system/CLAUDE.md 📄
├── ansible/        # System provisioning and automation — see ansible/CLAUDE.md 📄
├── systemd/        # User systemd services (9 units) — see systemd/CLAUDE.md 📄
├── docker/         # Docker Engine + compose templates — see docker/CLAUDE.md 📄
├── claude-code/    # Claude Code CLI + MCP servers — see claude-code/CLAUDE.md 📄
├── mcp/            # MCP registry servers.yaml → build.sh → Pi + vault (CC, Pi) MCP configs (C12)
├── harness/        # Claude Code ↔ Pi contract (C1–C14) + read-only check — not stowed; see harness/README.md
├── agents/         # shared-rules.md → build.sh → <!-- shared --> block in CC + Pi global files (C11) — not stowed
├── firefox/        # Multi-profile Firefox + Sway workspace integration — see firefox/CLAUDE.md 📄
├── kitty/          # Terminal emulator (primary)
├── foot/           # Lightweight terminal emulator
├── alacritty/      # Cross-platform terminal emulator
├── qutebrowser/    # Keyboard-driven web browser
├── rclone/         # Google Drive config (git-crypt encrypted — OAuth tokens) — see RECOVERY.md
├── zsh/            # Shell configuration (Zap plugins, aliases) — see zsh/CLAUDE.md 📄
├── profile/        # Shell profile settings
├── crush/          # Multi-provider AI coding TUI (Charmbracelet) — see crush/CLAUDE.md 📄
├── pi/             # Pi Coding Agent — minimal "primitives" alternative — see pi/CLAUDE.md 📄
├── ollama/         # Local LLM config (DeepSeek Coder V2, Llama 3.1) — see ollama/README.md
├── speech-dispatcher/ # speechd → piper (sd_generic + local_bin/piper-speak): Firefox Narrate/spd-say use ugla/bui/lessac; stow speech-dispatcher
├── pandoc/         # Pandoc defaults (md-pdf/md-docx, lang=is) + Obsidian Lua filter → ~/.local/share/pandoc (used by print-md)
├── mermaid/        # ~/.config/mermaid-puppeteer.json (mmdc → system Chrome); used by pandoc filter, snacks.image, <leader>mp
├── swappy/         # Screenshot annotation tool
├── grim/           # Screenshot tool (integrates with swappy/slurp)
├── mako/           # Notification daemon configuration
├── containers/     # Container/Podman configuration (minimal)
├── gnupg/          # GPG agent configuration (stow deploys to ~/.gnupg/)
├── luacheck/       # Lua linter configuration for Neovim development
├── udev/           # Device rules (MTP automount, input devices)
├── ranger/         # File manager (minimal, needs setup)
├── neomutt/        # Email client (needs post-reinstall setup — see system/CLAUDE.md)
├── claude-private/ # Encrypted submodule (git-crypt, GPG key 0FA08B1A9096B394) — stow-deployed
└── [app]/          # Per-application config directories
```

## Configuration Pattern

Each directory contains `.config/[app]` structure for GNU Stow deployment:

```bash
stow sway waybar neovim kitty   # Deploy multiple configs
stow -t ~ sway                 # Deploy single config
```

**Special cases:**
- `systemd/` — Must use `stow -R --no-folding systemd` (see `systemd/CLAUDE.md`)
- `claude-private/` — Encrypted submodule, intentionally stowed (deploys to `~/.claude/`)
- Subdirectory CLAUDE.md files use `.stow-local-ignore` to prevent deployment to `~/`

**Stow exclusions** (not stowed by Ansible):
`ansible/`, `system/`, `systemd/` (separate), `.git/`, hidden dirs

## Key Features

### Smart Shortcut System
Sway config uses structured comments (`## Category // Description // Icon ##`) parsed by
`sway-shortcuts.sh` into searchable rofi menus. See `sway/.config/sway/CLAUDE.md`.

### Development Integration
- **Neovim**: LazyVim + Claude Code + Database UI + Obsidian — see `neovim/.config/nvim/CLAUDE.md`
- **Crush**: Multi-provider AI coding TUI (Gemini, GPT, Ollama, Copilot) — see `crush/CLAUDE.md`
- **Pi**: Minimal terminal coding agent — "primitives, not features" alternative — see `pi/CLAUDE.md`
- **Ollama**: GPU-accelerated local LLM inference — see `ollama/README.md`
- **PostgreSQL 18**: Secure credential management via `pass` — see `ansible/DATABASE_SETUP.md`
- **Docker 28.4.0**: Container orchestration with VPN-friendly networking — see `docker/CLAUDE.md`
- **Languages**: Python/uv, Go, Rust, Node.js/FNM, R

### System Automation
- **Ansible**: Profile-based bootstrap for fresh installations
- **Multi-machine sync**: `dotfiles-sync` script with Waybar indicators — see `SYNC_WORKFLOW.md`
- **Credentials**: Encrypted vault with GPG/pass integration
- **Session backups**: Restic → Google Drive (nightly via systemd timer) — see `RECOVERY.md`
- **Systemd**: 9 user services for session automation — see `systemd/CLAUDE.md`

### Claude Code Integration
- **MCP servers**: Database access, web search, Google Workspace — see `claude-code/CLAUDE.md`
- **Notifications**: Hook-based forwarding to Mako — see `claude-code/CLAUDE.md`
- **Remote control**: herdr `claude-rc` tab (`prefix+alt+c`) + Neovim keymap — see `claude-code/CLAUDE.md`

### Google Account Routing Policy
When using Google Workspace tools (email, calendar, drive), always use the correct account:

| Account | Context | Use for |
|---------|---------|---------|
| `benedikt@klifursamband.is` | KI (Klifursamband Íslands) | KI emails, KI calendar events, KI Drive files |
| `bgovedur@gmail.com` | Personal | Personal emails, personal calendar, personal Drive |

**Routing rules:**
- KI/climbing association context → always `benedikt@klifursamband.is`
- Everything else → `bgovedur@gmail.com`
- When context is ambiguous, **ask which account** before proceeding

**Safety restrictions (STRICT):**

| Operation | bgovedur@gmail.com | benedikt@klifursamband.is |
|-----------|-------------------|--------------------------|
| Read/search/list | Allowed with approval | Allowed with approval |
| Send/reply/forward email | Ask user to confirm recipient + content first | **NEVER without explicit user instruction** |
| Create calendar event | Ask user to confirm details first | **NEVER without explicit user instruction** |
| Update/delete calendar event | Ask user to confirm | **NEVER without explicit user instruction** |
| Upload/share/delete Drive files | Ask user to confirm | **NEVER — ask user to do it manually** |
| Create/write Sheets/Docs | Ask user to confirm | **NEVER without explicit user instruction** |
| Trash/modify email | Ask user to confirm | **NEVER without explicit user instruction** |

**Hard rules:**
- **NEVER delete** anything on either account without the user explicitly requesting it
- **NEVER send email** on either account without the user explicitly requesting it and confirming the content
- **KI account is read-only by default** — all write operations require the user to explicitly instruct them, state what to write, and confirm before execution
- **Always show the full operation details** (recipient, subject, body, event details) before executing any write operation
- When in doubt, default to **read-only** — suggest the action and let the user decide
- **Draft over send** — when composing emails, always create a draft first unless the user explicitly says to send

### Wayland Environment
- herdr panes inherit the graphical env from the server that launched them (no per-pane refresh needed) — see `systemd/CLAUDE.md`
- System-level fixes (Thunderbolt, VPN) — see `system/CLAUDE.md`

## Common Operations

```bash
# Deploy configurations
cd ~/.dotfiles && stow sway waybar neovim

# Sway
sway -C ~/.config/sway/config    # Test config
swaymsg reload                   # Reload

# Ansible bootstrap
cd ~/.dotfiles/ansible
ansible-playbook bootstrap.yml --extra-vars "profile=work_laptop"

# Database — see ansible/DATABASE_SETUP.md
psql bgo                         # Connect to default database

# Docker — see docker/CLAUDE.md
docker compose up -d             # Start services

# Sync — see SYNC_WORKFLOW.md
dotfiles-sync                    # Commit, pull, push all repos

# Script development
chmod +x ~/.local/bin/new_script.sh
```

## Script Dependencies

Common dependencies across custom scripts:
- rofi, jq, waybar, libnotify-bin (notify-send)
- playerctl (media control), pandoc + xelatex (PDF)
- arecord + faster-whisper (voice-input), wl-clipboard

## Development Notes

### Adding Configurations
1. Create directory with `.config/[app]` structure
2. Add application configs inside
3. If substantial, create a CLAUDE.md (see context architecture guidelines)
4. Deploy with `stow [app]`

### File Editing
Edit source files in this repository, not deployed locations in `~/.config/`.

## Cross-Reference Index

| File | Content |
|------|---------|
| `sway/.config/sway/CLAUDE.md` | Compositor config, workspaces, shortcuts, scratchpads |
| `neovim/.config/nvim/CLAUDE.md` | 75+ plugins, AI integration, database UI, keymaps |
| `tmux/.config/tmux/CLAUDE.md` | Session management, plugins, Wayland env fix — **retired on laptops**, kept for the `agent_server` profile |
| `docker/CLAUDE.md` | Daemon config, VPN networking, scripts, compose templates |
| `claude-code/CLAUDE.md` | MCP servers, notification hooks, remote control, shared skills (with pi) |
| `crush/CLAUDE.md` | Multi-provider AI coding TUI, Ollama integration, cloud provider setup |
| `pi/CLAUDE.md` | Pi Coding Agent — minimal customizable harness, XDG override, native MCP (deferred exposure), shared skills (with Claude Code) |
| `systemd/CLAUDE.md` | 9 user service units, deployment, activation |
| `zsh/CLAUDE.md` | Zap plugins, aliases, exports, Wayland env fix, stow conflict |
| `waybar/CLAUDE.md` | Modules, git-sync status, custom scripts, clipboard |
| `system/CLAUDE.md` | Hardware fixes, GPU, credentials, installation, post-reinstall TODOs |
| `firefox/CLAUDE.md` | Multi-profile setup, deploy script, Sway workspace integration |
| `local_bin/CLAUDE.md` | ~28 scripts by category, dependencies, adding new scripts |
| `ansible/CLAUDE.md` | Profile-based provisioning, 10 roles, hardware detection |
| `ollama/README.md` | Local LLM setup (DeepSeek, Llama), GPU configuration |
| `ansible/DATABASE_SETUP.md` | PostgreSQL 18 setup, credential management |
| `SYNC_WORKFLOW.md` | Multi-machine sync architecture |
| `SYNC_DEPLOYMENT.md` | Sync system deployment guide |
| `/home/bgo/CLAUDE.md` | Global workspace context |

---

*Last reviewed: 2026-11-29*
