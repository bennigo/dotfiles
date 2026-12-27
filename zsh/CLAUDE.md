# Zsh Configuration

Shell configuration with Zap plugin manager, modular aliases/exports, and Wayland integration.

## File Structure

```
zsh/.config/zsh/
├── .zshrc            # Main config: Zap plugins, keybinds, tool integrations
├── aliases.zsh       # Command aliases (SSH hosts, safety wrappers, navigation)
├── work.zsh          # Work SSH aliases + DB host names (git-crypt; sourced by aliases.zsh, skipped while locked)
├── exports.zsh       # Environment variables, PATH, credentials, Wayland fix
├── aliases-claude.zsh # Claude Code launch tiers (cc/cca/ccf/ccp/ccl)
├── aliases-ai.zsh    # Claude Code w/ alt backends: cc-kimi/cck, cc-deepseek/ccd
├── aliases-pi.zsh    # Pi coding agent aliases
├── aliases-sync.zsh  # Sync-related aliases (dotfiles-sync, sync-status)
├── hooks-sync.zsh    # Sync-related shell hooks
├── history.zsh       # Shell history config (sourced LAST in .zshrc; re-applied via reload-history)
├── .zshenv           # Minimal env init (has stow conflict — use stow -R --ignore='\.zshenv' zsh)
├── api-keys.sh       # Inventory + manual loader for API keys; NOT sourced at login (each tool reads its own key from pass)
```

## Plugin Manager (Zap)

Plugins loaded via `plug` in `.zshrc`:

| Plugin | Purpose |
|--------|---------|
| `zsh-users/zsh-autosuggestions` | Command suggestions from history |
| `zap-zsh/supercharge` | General enhancements |
| `zap-zsh/vim` | Vim mode |
| `zap-zsh/zap-prompt` | Prompt configuration |
| `zap-zsh/fzf` | Fuzzy finder integration |
| `zap-zsh/exa` | Modern ls replacement (eza) |
| `zsh-users/zsh-syntax-highlighting` | Syntax highlighting |
| `hlissner/zsh-autopair` | Auto-pairing brackets/quotes |
| `urbainvaes/fzf-marks` | FZF bookmarks |
| `esc/conda-zsh-completion` | Conda completions |

## Key Settings

- **History**: config lives in `history.zsh` (sourced last in `.zshrc`); file at
  `~/.local/state/zsh/history` (XDG state, outside this repo), 1,000,000 entries
  (`HISTSIZE=SAVEHIST=1000000`). `INC_APPEND_HISTORY` saves commands immediately,
  but `SHARE_HISTORY` and `INC_APPEND_HISTORY_TIME` are explicitly disabled.
  Each new shell loads the full saved history; existing shells keep their own
  history view without importing commands from other terminals or herdr panes.
  Already-running shells can adopt this with `reload-history`, which reapplies
  settings without importing saved entries. Previously imported commands remain
  in those shells; new shells start with the new behavior.

> ⚠️ **The `source history.zsh` line must stay at the END of `.zshrc`, after every
> `plug` call.** The `zap-zsh/supercharge` plugin sets `HISTFILE`/`HISTSIZE`/`SAVEHIST`
> when it loads, silently overriding anything configured earlier (this is what previously
> caused history to be lost and to live inside the repo).
- **Prompt**: machine name first (`eldey` blue, `holuhraun` magenta, others yellow), set in `.zshrc` after `zap-prompt`
- **Editor**: `nvim`
- **Terminal**: `foot`
- **Browser**: Firefox

## Custom Keybinds

| Binding | Action |
|---------|--------|
| `Ctrl+Space` | Accept autosuggestion |

> `Ctrl+H`, `Ctrl+F` and `Ctrl+L` used to run `tmux-sessionizer` / `tmux-cht`. Both commands
> were already absent from PATH, and tmux is retired on this laptop (2026-09-23), so the
> bindings were removed. herdr's `prefix + o` picker (`herdr-sessionx`, fzf + zoxide) covers
> the same ground. See `systemd/CLAUDE.md` → "herdr persistence".

## Notable Aliases

- **SSH hosts**: `rek`, `gpsplot`, `insar`, `strokkur`, `yang`, etc.
- **Safety wrappers**: `cp -i`, `mv -i`, `rm -i`
- **Navigation**: `j`/`f`/`z` (zoxide), `g` (lazygit), `v` (nvim)
- **Config shortcuts**: `vrc` (nvim config), `sync` (dotfiles-sync)

## PATH Extensions

Includes: Rust cargo, Go, Node.js (fnm), Neovim (custom build), miniforge3, Deno, `~/.local/bin`

## Wayland Environment Fix (`exports.zsh`) — retired with tmux

This used to hold `refresh-wayland-env`, which pulled fresh `WAYLAND_DISPLAY`, `SWAYSOCK` and
`DISPLAY` out of the tmux session env for shells restored by tmux-continuum before Sway had
started, plus an `_auto_refresh_wayland_precmd` hook that retried it each prompt and a
`_tmux_track_conda` hook that forked `tmux set-option` on every prompt.

**All three are gone as of 2026-09-23.** They were guarded on `$TMUX` and therefore already
inert, and the case they existed for no longer arises: herdr panes inherit the graphical
environment from the server that launched them. The conda-tracking job is now done by
`_mamba_autoenv` in the same file, which reactivates from a `.mamba-env` file — no per-prompt
fork. See `systemd/CLAUDE.md` → "herdr persistence".

## Database Integration (`exports.zsh`)

A `pg_url` function builds PostgreSQL connection strings from `~/.pgpass` entries — used to
set MCP server environment variables for Claude Code database access.

## Stow Note

`zsh/.zshenv` has a pre-existing conflict. Deploy with:
```bash
stow -R --ignore='\.zshenv' zsh
```

## Cross-References

- **herdr persistence**: `systemd/CLAUDE.md` (resume hints, env inheritance)
- **Sync system**: `SYNC_WORKFLOW.md` (aliases-sync.zsh, hooks-sync.zsh)
- **Claude Code MCP env vars**: `claude-code/CLAUDE.md`
- **Top-level overview**: `../CLAUDE.md`

---

*Last reviewed: 2026-04-11*
