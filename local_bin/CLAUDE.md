# Custom Scripts (local_bin)

Executable scripts deployed to `~/.local/bin/` via GNU Stow.

## Scripts by Category

### Obsidian / Vault
| Script | Purpose |
|--------|---------|
| `vault-create-daily` | Create daily notes from canonical template (standalone, outside Obsidian) |
| `vault-jot` | Quick capture to daily note (rofi popup or CLI mode) |
| `sway-nvim-toggle` | Toggle Neovim Obsidian scratchpad windows (today/new/quick/template modes) |
| `run_nvim_obsidian.sh` | Launch Neovim with Obsidian vault |

### Firefox / Browser
| Script | Purpose |
|--------|---------|
| `firefox-profile` | Launch/focus Firefox profiles on dedicated Sway workspaces |
| `toggle-firefox-scratchpad` | Toggle default Firefox between tiled and scratchpad |

### Media / Screenshots
| Script | Purpose |
|--------|---------|
| `sway-screenshot` | Wayland screenshot (fullscreen/window/region modes) |
| `run_screenshot.sh` | Screenshot wrapper with default directory handling |
| `run_swappy.sh` | Clipboard image annotation/editing |
| `print-md` | Markdown → print (default) / `--pdf` / `--docx` / `--view` (zathura preview; Typst ≈1 s) via `pandoc -d md-{pdf,typst,docx}`; `--typst`/`--latex` pick the PDF engine — defaults + Obsidian filter in stow pkg `pandoc` (`~/.local/share/pandoc/`): `lang: is`, wikilinks → text, callouts → labelled quotes, first `#` → title. Exports go to `~/Documents/md-export` (`-o`/`$MD_EXPORT_DIR`) |
| `zathura-tabs` | Open a directory's PDFs (or explicit files) as Sway tabs on workspace `pdfs`; Super+h/l switches documents while ordinary Zathura stays in the scratchpad |
| `clip2path` | Paste in kitty: text as text, an image as the path of a saved file |
| `sat-viewer`, `sat` | Newest satellite images from the vault, in the Sway scratchpad or in the terminal |

### Voice / Speech
| Script | Purpose |
|--------|---------|
| `voice-input` | Speech-to-text via faster-whisper with Wayland clipboard (auto/en/is) |
| `phone-transcribe` | Phone audio on stdin → Icelandic large-v3 transcription only on stdout; uses yt-transcribe venv, deletes temporary laptop audio. Android client source: `local_bin/.local/share/phone-voice/say-eldey.sh`; download copy exposed as `~/say-eldey.sh`. Termux:Widget foreground toggle records (max 120s), sends via Tailscale SSH, copies transcript to phone clipboard without submitting a prompt. Needs Termux:API, openssh, util-linux (flock). Failed transcription preserves audio for retry; latest text stays in phone `~/.local/state/say-eldey/last-transcript.txt`. |
| `read-aloud` | TTS with piper (Python, runs in the piper-tts uv venv via sh/python polyglot). Detects language per paragraph (lingua): Icelandic → `ugla`/`bui`, English → `lessac`; other languages translated first (Claude Haiku `claude-haiku-5-5`, ollama fallback; `--local` = ollama only) into `--to en` (default) or `--to is`, one batch ahead of the voice. Input: file (.md/.pdf/.docx/.odt/.html), stdin or primary selection. PDFs with <20 words of text layer (scans, text-as-outlines) are OCR'd: `pdftoppm -r 300` + `tesseract -l isl+eng` per page in parallel (`READ_ALOUD_OCR_LANGS`), then paragraphs that are <70% real words (figure labels, formulas) are dropped. Second call stops (toggle, session/process group). `--print` dry run, `--fg`, `--rate`, `--voice`, `--en-voice`, `--lang`, `--no-translate`. `--pause` toggles SIGSTOP/SIGCONT on the group. Icelandic is normalized with Miðeind `tokenizer` (abbreviations expanded so "kl."/"t.d." neither get spelled nor end sentences; dates/ordinals → "tólfta desember", "þriðja lið"; %/kr., units via `UNITS`/`_BASE` declined by the preceding preposition or object-taking verb via `PREP_CASE` — "frá tveimur millimetrum", "kostar eina krónu"; 1–4 and 21–94 ending in 1–4 spelled in gender+case; "um" deliberately kept nominative ("er um tveir millimetrar")) and spoken sentence by sentence with `length_scale 1.08`, `noise_w 0.9`; 0.35 s pause per sentence, +0.3 s per paragraph (A/B-chosen 2026-12-09). Stdin is read only when it is a pipe/file (sway gives /dev/null). Sway: `$mod+Alt+r` read/stop, `$mod+Alt+Shift+r` (→ is), `$mod+Alt+p` pause |
| `piper-speak` | speech-dispatcher → piper bridge (`sd_generic`, see `speech-dispatcher/`): text on stdin, `<voice> <rate 0..200>` → `pw-play --raw`. Icelandic voices: text goes through `read-aloud --normalize` (same normalization) and piper gets `length_scale ×1.08`, `noise_w 0.9`, `--sentence-silence 0.35`. Gives Firefox Narrate / `spd-say` / Orca the Icelandic voices |
| `whisper-file` | Icelandic text from one audio file (used from the phone) |

### Writing
| Script | Purpose |
|--------|---------|
| `greynir-lint` | GreynirCorrect (Icelandic grammar/spelling) → JSON lines with 0-based line/byte-col ranges + suggestion. Markdown-aware masking. Runs on the `reynir-correct` uv tool's Python (`env -S` shebang). Used by Neovim `user/prose.lua` |

### MTP / Device Mounting
| Script | Purpose |
|--------|---------|
| `mtp-automount` | MTP device automounter with friendly names (YoloBox etc.) |
| `mount-yolobox` | Convenience wrapper for YoloBox mounting |
| `umount-yolobox` | Unmount YoloBox |
| `rofi-mount-menu` | Interactive rofi UI for USB disk and MTP mount/unmount |

### VPN
| Script | Purpose |
|--------|---------|
| `vpn-public` | Public VPN client with backend dispatch (VPN Gate active, Mullvad placeholder); subcommands: `up <CC>`, `down`, `status`, `list`, `refresh`, `backend`. Uses NetworkManager via nmcli; refuses to run when work `openconnect` is active |
| `vpn-public-menu` | Rofi country picker that calls `vpn-public list` (backend-agnostic) and dispatches `up <CC>` |
| `vpn-vedur` | Work VPN without Cisco's client, terminal only (works over SSH): Microsoft login in a hidden Chrome, approve on the phone, then `openconnect`. Password from `pass`. `[on]`, `test` (off again after 10 min), `status` (delay, loss, traffic, dropouts), `speed` (also with Cisco on), `off`, `menu` (the Super+c window on eldey). No sudo password: `/etc/sudoers.d/50-work-vpn` allows only the helper. Needs the root helper `/usr/local/sbin/work-vpn` from the Ansible role `work`. Only work addresses go through it. Tests: `tests/test_vpn_vedur.py` |
| `clone-repos` | Clones the git repositories a machine should have, same places as on the other one. List (private): `2.Areas/Dotfiles/git-repos.txt` in the vault. Leaves existing ones alone, never pulls or pushes |
| `mount-ananas` | CIFS mounts from `ananas.vedur.is`; local tree mirrors the server (`\\ananas.vedur.is\vinnugogn\x` → `~/mnt/ananas/vinnugogn/x`). Mounts the whole share by default (fewest mount points), falls back to the exact path. `[up] [--rw] [--exact] [PATH]`, `down [PATH]`, `status`, `path PATH` (UNC → local). No credentials file: password from `pass accounts/bgo` piped via stdin into `PASSWD` for `mount.cifs`. Needs `cifs-utils` + vpn-vedur |

### Sync / Dotfiles
| Script | Purpose |
|--------|---------|
| `dotfiles-sync` | Enhanced sync: dotfiles + claude-private + password-store repos. The vault (`--vault-only`): merge and push only, under the vault's own lock; on a conflict no file is touched and it exits 3. holuhraun also commits: job `vault-sync` in `ansible/machines/roles/jobs`. Tests: `tests/test_vault_sync.py`, `tests/test_store_sync.py` |
| `gitleaks-staged` | Used by the pre-commit hooks here and in the vault: blocks a commit with a secret in it |
| `deploy-sync-scripts` | Deploy sync scripts from dotfiles to system |
| `setup-sync` | Quick setup for password-store and dotfiles sync |
| `setup-sync-complete` | Complete sync system setup with systemd timer |

### Sway / Window Management
| Script | Purpose |
|--------|---------|
| `toggle-libreoffice.sh` | Toggle LibreOffice scratchpad window |
| `sway-displays-menu` | `$mod+F7` rofi Displays menu: re-apply kanshi layout, identify screens (swaynag labels), mirror laptop (asks which screen when several — plain F7 refuses then), arrange with wdisplays. Prompt shows the active kanshi profile |
| `sway-scratch` | Output-aware scratchpad toggle: `sway-scratch '<criteria>' ['<extra cmds>']`. With kanshi targets (`$XDG_RUNTIME_DIR/sway-scratch-targets`, written by `sway/scripts/workspace-layout.sh`) shows Zathura on the `pdf` screen, the floating terminal on the `term` screen and everything else on the `other` screen, sized in `ppt`; without targets it is plain `scratchpad show`. Used by all scratchpad bindings + obsidian/nvim/libreoffice/detrend toggles |
| `sway-obsidian-toggle` | `$mod+Shift+o`: go to Obsidian on workspace 7 (again = back; launches if not running). Was a scratchpad toggle until 2026-11-04 |
| `sway-debug` | GDM session launcher (`sway.desktop` → `Exec=sway-debug`). **`/usr/local/bin/sway-debug` symlinks here** (GDM's PATH lacks `~/.local/bin`). Logs to `~/.local/share/sway/sway-session.log{,.prev}`. Forces atomic KMS (unsets `WLR_DRM_NO_ATOMIC`, also commented out in `ollama/.config/environment.d/nvidia-wayland.conf`) — `touch ~/.config/sway/legacy-kms` re-enables `WLR_DRM_NO_ATOMIC=1`. Background: login loop 2026-11-04 when dock monitor was present at login (legacy pageflip EBUSY → no outputs → abort). |

### Office / Applications
| Script | Purpose |
|--------|---------|
| `libreoffice` | Flatpak wrapper for LibreOffice |
| `office` | Simple LibreOffice launcher |

### Claude Code
| Script | Purpose |
|--------|---------|
| `claude-notify` | Forward Claude Code notification hooks to Mako via notify-send |
| `claude-statusline` | `statusLine` command in `~/.claude/settings.json`: model, directory, output style, then prompt cache state (`cache 97% 42m`; yellow `cache cold, 1 miss: ttl_expired_5m`). Passes its input on to `claude-summary-guard --record`. Called by repo path, not via `~/.local/bin` (listed in `local_bin/.stow-local-ignore`) |
| `claude-summary-guard` | Hooks (UserPromptSubmit, PreCompact) + `--record` from the statusLine: nudges `/session-summary --auto` at ~80% context, blocks the first auto-compact once if no summary was written. See `claude-code/CLAUDE.md` |
| `herdr-tab-namer` | `herdr-tab-namer.service` (socket `events.subscribe`): keeps every tab label `"<position>. <name>"`. Position = what `prefix+1..9` reaches — **not** herdr's `tab.number`, a stable id never reused after close/move. Name = yours if you renamed the tab, else automatic (agent → `claude·<conversation title>` (Claude Code sets the terminal title to the topic) or `pi·<topic>` (pi extension `tab-title.ts`: session `/name`, else first prompt), cut at 34 chars; else foreground program; idle shell → cwd basename or `zsh`). Rename a tab to nothing/a number to give it back to auto-naming. `--once` (`prefix+alt+n`), `--dry-run`. Replaced `herdr-renumber-tabs` (2026-12-08), which used `tab.number` and so mislabelled tabs. `herdr-remote-control` / `herdr-harpoon` match labels without the prefix |
| `herdr-ws-sort` | `prefix+alt+s`: move the 9 most-recently-used workspaces (`~/.cache/herdr/ws-history`) into slots 1–9 for `prefix+shift+1..9`, keeping their relative order. On demand only. `--dry-run`, `-n N` |
| `herdr-ws-template` | Called by `herdr-sessionx` for every new workspace: tabs `claude` / `pi` (typed at the prompt, not started) / `zsh`. `HERDR_WS_TEMPLATE=0` skips it |
| `herdr-pair-toggle` | herdr's direct `alt+c` / `alt+p` (`herdr-pair-toggle claude alt+c`, `… pi alt+p`): jump between Neovim and its Claude Code / Pi pane (pairs in `$XDG_RUNTIME_DIR/herdr-pair/<name>/`, written by `user/herdr_pane.lua`), else forward the key to the focused pane. `focus ID` focuses any pane via the socket's `pane.focus` (the CLI has no focus-by-id). Needs `socat`, `jq` |

### Pi
| Script | Purpose |
|--------|---------|
| `pi-local` | Run Pi on a local Ollama model with a lean context: `pi-local [model] [pi options]`, alias `pil`. Drops extensions, skills, templates and context files and keeps four tools, so ~1.4K tokens go out before the first prompt instead of ~26K in full Pi, which starves a 32K model. `--rules` loads AGENTS.md/CLAUDE.md (~10K more), `--list`, `--dry-run`, `PI_LOCAL_MODEL`, `PI_LOCAL_TOOLS`. A model that declares no tool support in Ollama starts chat only. Default `nemotron-3.5-bolt-e4b-32k`. Three traps it removes: a bare pull runs at Ollama's 4096 default (`--ctx MODEL` makes a copy with `num_ctx 32768`), a model missing from `models.json` gets a one-token reply (it is registered on first launch, with summarization thresholds to fit its window), and a resident 7 GB model squeezes the next one (others are stopped first). `--list` tabulates tools, thinking, window and registration for every installed model. Loads `extensions/local-models.ts`, so `/locals` and Ctrl+8 / Ctrl+9 work in a lean session. See `pi/CLAUDE.md` |
| `reapply-pi-patch.sh` | After `pi update`: makes Pi remember a key from `pass` instead of asking for every call |

### Audio / Notifications
| Script | Purpose |
|--------|---------|
| `spotify-notify` | Spotify track change notifications via playerctl + notify-send |
| `notify-unit-failure` | Shows a failed job and its last error lines, long strings hidden. Started by `notify-failure@.service` |

### System / Utility
| Script | Purpose |
|--------|---------|
| `sign-pdf` | Add signature image to PDF documents (Python) |
| `sendsshKey.sh` | SSH public key deployment helper |
| `getnf` | Nerd Font installer (third-party, maintained by trimclain) |
| `setup-family-laptop` | Create isolated credentials for family laptops |
| `sleep-guard` | Every suspend/hibernate goes through it (sway keys, swayidle, lid scripts, herdr-powermenu). If a logind block inhibitor refuses the sleep: critical notification naming the blocker, `--screen-off` restores outputs. Also `/usr/local/bin` (root, from udev). See `system/CLAUDE.md` Hibernation |
| `ac-unplug-watch` | User service `ac-unplug-watch.service`: on AC online→offline removes `$XDG_RUNTIME_DIR/keep-awake`, refreshes Waybar (RTMIN+19), notifies. `--once` applies the rule to the current state |
| `battery-guard` | Root, `battery-guard.timer`: hibernates at ≤5% on battery ignoring inhibitors (UPower's 10% action can be blocked). `/usr/local/bin` |
| `tmp-size-check` | Notify when `~/tmp` passes a limit (default 20 GB). Daily via `tmp-size-check.timer` |
| `recovery-stick` | `write DIR [--extra FILE]` puts the private GPG key (still passphrase-locked), the `pass` folder, the same for the locked store if there is one, README and checksums on a USB stick, then opens every password using only the stick; `test DIR` repeats that. Keeps the previous copy, refuses keys without a passphrase and drives that are not removable. Two sticks, one away from home. Tests with made-up keys: `tests/test_recovery_stick.py` |
| `refill-stick` | `sudo bash ~/.local/bin/refill-stick IMAGE.iso /dev/disk/by-id/usb-…` erases a USB stick, writes a signature-checked Ubuntu image, reads it back, and adds an empty `RECOVERY` partition for `recovery-stick`. Asks for `ERASE` first; refuses `/dev/sdX` names and disks over 70 GB. `--resume` skips the writing, `--no-header` goes on without the LUKS header in `/dev/shm`, `--test IMAGE FILE` runs it on a file. Uses `gnudd`: with Ubuntu's default (uutils) `dd` the direct read-back from a real stick came back empty (2026-12-27, cause not confirmed) |
| `router-watch` | Python, `router-watch.timer` every 15 min: one read-only SSH call to the home router, compared with the last run. Urgent (changed setting, firmware, SSH keys, firewall rules, listening ports, accounts, cron, password login, admin login from outside the LAN, remote-access change, router refusing our key) → centred Mako alert that stays until clicked (`[app-name=router-watch]`). Routine (new device, failed logins, outside key logins, restart) → `router-watch digest`, sent Mondays by `router-watch-digest.timer`. `--accept` records a planned change without alerting; `events`, `devices`, `test-alert`. Settings come from an allow-list, so no password or WiFi key leaves the router. Config `~/.config/home-network/router-watch.conf` (host, port, `new_device_urgent`), state `~/.local/state/home-network/watch/`: both outside the repo. Away from home it exits quietly (needs the router's SSH host key and its MAC as default gateway). On a machine without a screen: `key` (a key file instead of the agent) and `ntfy` (alerts to the phone) in the config. Such a key is limited on the router to `/jffs/router-watch.sh`, made with `router-watch router-script`: write it again when `REMOTE_SCRIPT` changes. Tests: `tests/test_router_watch.py` |
| `sandbox-grants-diff` | What snap and flatpak programs may do, compared with last time |
| `herdr-header-overlay`, `herdr-waybar-recording` | Header on top of the screen; recording status for waybar |
| `qmapshack-x` | QMapShack under XWayland, until 1.20.2 |

### Passwords
| Script | Purpose |
|--------|---------|
| `pass` | `/usr/bin/pass`, but `pass -c` stays out of the clipboard history: while a sign file (`$XDG_RUNTIME_DIR/clipboard-secret.*`) exists, `clipse-listen` saves nothing |
| `passl` | The locked store: own folder and GPG key (`~/.password-store-locked`, `~/.gnupg-locked`), passphrase asked for every time in the terminal. Refused without a terminal. Needs `default-cache-ttl 0`, `max-cache-ttl 0`, `no-allow-external-cache` and `pinentry-curses` in that folder's `gpg-agent.conf` |
| `locked-volume` | Encrypted volume for the locked store on a machine that starts by itself: `make`, `open` (after every restart), `close`, `status`, `remove`. `passl` and `recovery-stick` say so when it is closed. Stores get there with `system/scripts/copy-password-store` |
| `clipse-listen` | Fills the clipboard history. Replaces `clipse -listen`, which also saves passwords. Run again to restart |

### Backup
| Script | Purpose |
|--------|---------|
| `backup-home` | Encrypted backup with restic of the folders in `~/.config/backup/SET/`: `list`, `init`, `run`, `check`. Also dumps databases, and saves only what git knows from repositories full of data. Alerts to the phone, or the screen when that fails: once when the last backup is over 26 hours old, and when something in the list is missing. Never saves `ki-idkendur`. Tests: `tests/test_backup_home.py` |
| `daily-watch` | Tells the phone once, and again after 7 days, when the spare would not be ready. `server` (holuhraun): old backup, own jobs that stopped, git servers out of reach, full disk. `work` (eldey): work over a day old that is on no git server, home server off (on the screen, because the phone messages come from there). `--print` shows all of it and sends nothing. Skips folders in `~/.config/daily-watch/ignore`. Tests: `tests/test_daily_watch.py` |
| `vault-sync` | Commits, merges and pushes the notes; timer every 15 minutes on eldey and holuhraun. A conflict changes nothing and goes to the phone. Leaves notes alone that changed in the last 2 minutes. Tests: `tests/test_vault_sync.py` |
| `takeover` | On the spare, when the other machine is gone: puts the folders and databases from `~/backup/NAME` in place, after moving its own folders to `~/before-takeover`. `--try FOLDER` touches nothing else, `undo` puts them back. Refuses a second time until `~/before-takeover` is moved away; never says Ready when a database was skipped. Leaves the notes, dotfiles, timers and backup settings alone. Tests: `tests/test_takeover.py` |
| `backup-claude-sessions` | Restic backup of session transcripts (`.claude/projects`, `.pi-sessions`, `shell-snapshots`, `history.jsonl`) to Google Drive. Nightly via `backup-claude-sessions.timer`. Requires `pass show restic/ai-sessions` + rclone `bgovedur:` remote. |
| `gogn-sync-imo` | Additive sync of `hytrodata`, `sildata`, `tremdata` from `/mnt_data` to the gogn drive. **Never `--delete`**: gogn holds years the servers have pruned; changed files go to `<dataset>/.rsync-replaced/<date>/`. Default = current year (via `gogn-sync-imo.timer`), `--full` = everything (hours), `sildata` year by year with the newest first; `--years 2018-` or `--years 2001-2001` limits it. Stops with rc 1 and a notification if `/mnt_data` or the drive disappears mid-run (a USB drop remounts gogn as a new device). If `/mnt_data` is unreachable at start it exits 75, so the unit's `RestartForceExitStatus=75` retries after `RestartSec=30min`. Logs in `~/.local/state/gogn-sync-imo/`. |

## Dependencies

Core dependencies used across multiple scripts:

| Package | Used by |
|---------|---------|
| `rofi` | vault-jot, rofi-mount-menu, sway-nvim-toggle |
| `jq` | sway-nvim-toggle, claude-notify, firefox-profile |
| `libnotify-bin` (notify-send) | claude-notify, spotify-notify |
| `playerctl` | spotify-notify |
| `wl-clipboard` | voice-input, sway-screenshot |
| `grim` + `slurp` | sway-screenshot, run_screenshot.sh |
| `swappy` | run_swappy.sh |
| `pandoc` + `xelatex` | print-md |
| `faster-whisper` | voice-input |
| `piper-tts` (uv tool, `--with lingua-language-detector --with anthropic --with tokenizer`) + voices in `~/.local/share/piper` + `pw-play --raw`/`aplay`; ollama (fallback); `tesseract-ocr tesseract-ocr-isl` + poppler `pdftoppm` (OCR) | read-aloud |
| `reynir-correct` (uv tool) | greynir-lint |
| `typst`, `mmdc` (mermaid-cli, uses system Chrome) | print-md (optional) |
| `gio` | mtp-automount |
| `python3`, `swaymsg`, `zathura` | zathura-tabs |

## Adding New Scripts

1. Create script in `local_bin/.local/bin/`
2. Make executable: `chmod +x local_bin/.local/bin/your-script`
3. Redeploy: `stow -R local_bin`
4. If it has new dependencies, note them above

Edit the repo file, never the deployed path. An editor that saves by rename replaces the
stow link with a real file, and the edit never reaches the repo: `gogn-sync-imo` picked up
its exit-75 retry that way (2026-11-09) and sat as an uncommitted copy until 2026-12-19.
When `stow -n local_bin` reports a conflict, `cmp` both copies first and adopt the newer
one before relinking. `claude-statusline` is deliberately not linked (`.stow-local-ignore`).

## Cross-References

- **Sway keybindings**: `sway/.config/sway/CLAUDE.md`
- **Systemd services**: `systemd/CLAUDE.md` (spotify-notify.service, mtp-automount@.service)
- **Claude Code hooks**: `claude-code/CLAUDE.md` (claude-notify)
- **MTP system setup**: `system/CLAUDE.md` (udev rules, helper scripts)
- **Sync workflow**: `SYNC_WORKFLOW.md`
- **Session backups**: `RECOVERY.md` (restic restore), `systemd/CLAUDE.md` (backup timer)
- **Top-level overview**: `../CLAUDE.md`

---

*Last reviewed: 2026-04-11*
