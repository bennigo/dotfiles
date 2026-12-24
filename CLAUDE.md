# CLAUDE.md

Personal dotfiles repository for Sway-based Linux desktop environment.
Uses modular GNU Stow deployment and hub-and-spoke documentation.

## ⛔ Credentials

Never print secrets: no `env`/`printenv`/`set`, no reading credential files, no unredacted `pass show`.
Full rules and safe patterns: "Credentials" in `agents/shared-rules.md` (already loaded through both global
instruction files). Pi's `pg.ts` extension also enforces this for postgres.

## Documentation Architecture

This repo uses hierarchical CLAUDE.md organization — detailed context lives in subdirectory
files; this file is the routing table. See `~/.claude/CLAUDE.md` for the full context
architecture guidelines. Subdirectories with their own CLAUDE.md are marked with `📄` below.

## System Environment

- **Hardware**: ThinkPad P1 Gen 6, NVIDIA RTX 2000 Ada (8GB VRAM)
- **OS**: Linux (Ubuntu 26.04 LTS "Resolute Ringtail"), x86_64
- **Desktop**: Sway (Wayland) + Waybar + Rofi + Mako + Kitty/Foot
- **Package managers**: apt, snap, flatpak

## Directory Structure

```
.dotfiles/
├── sway/           # Sway compositor — see sway/.config/sway/CLAUDE.md 📄
├── waybar/         # Status bar with custom modules — see waybar/CLAUDE.md 📄
├── neovim/         # LazyVim-based IDE (75+ plugins) — see neovim/.config/nvim/CLAUDE.md 📄
├── tmux/           # Multiplexer — RETIRED on laptops; agent_server only 📄
├── local_bin/      # Custom executable scripts — see local_bin/CLAUDE.md 📄
├── system/         # System configs, hardware, installation — see system/CLAUDE.md 📄
├── ansible/        # System provisioning and automation — see ansible/CLAUDE.md 📄
├── systemd/        # User systemd services and timers — see systemd/CLAUDE.md 📄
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
- **Systemd**: user services and timers for session automation — see `systemd/CLAUDE.md`

### Claude Code Integration
- **MCP servers**: Database access, web search, Google Workspace — see `claude-code/CLAUDE.md`
- **Notifications**: Hook-based forwarding to Mako — see `claude-code/CLAUDE.md`
- **Remote control**: herdr `claude-rc` tab (`prefix+alt+c`) + Neovim keymap — see `claude-code/CLAUDE.md`

### Google Account Routing Policy
KI context → `benedikt@klifursamband.is` (read-only by default); everything else → `bgovedur@gmail.com`.
Full rules: "Google accounts" in the shared hard rules (`agents/shared-rules.md`, loaded via `~/.claude/CLAUDE.md`).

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
| `systemd/CLAUDE.md` | User service units, deployment, activation |
| `zsh/CLAUDE.md` | Zap plugins, aliases, exports, Wayland env fix, stow conflict |
| `waybar/CLAUDE.md` | Modules, git-sync status, custom scripts, clipboard |
| `system/CLAUDE.md` | Hardware fixes, GPU, credentials, installation, post-reinstall TODOs |
| `firefox/CLAUDE.md` | Multi-profile setup, deploy script, Sway workspace integration |
| `local_bin/CLAUDE.md` | Scripts by category, dependencies, adding new scripts |
| `ansible/CLAUDE.md` | Profile-based provisioning, roles, hardware detection |
| `ollama/README.md` | Local LLM setup (DeepSeek, Llama), GPU configuration |
| `ansible/DATABASE_SETUP.md` | PostgreSQL 18 setup, credential management |
| `SYNC_WORKFLOW.md` | Multi-machine sync architecture |
| `SYNC_DEPLOYMENT.md` | Sync system deployment guide |

---

*Last reviewed: 2026-11-29*
