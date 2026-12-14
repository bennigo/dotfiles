# Sway Wayland Compositor Configuration

This directory contains the complete Sway configuration with power-aware behavior and Nvidia GPU support.

## Overview

**Compositor**: Sway (i3-compatible Wayland compositor)
**GPU**: Nvidia RTX 2000 Ada Generation (AD107GLM)
**Driver**: Nvidia 575 (waiting for 580 in Ubuntu 25.04 repos)
**System**: Ubuntu 25.04, Kernel 6.14.0-33-generic

## Configuration Structure

```
sway/
├── .config/sway/
│   ├── config                    # Main Sway configuration
│   ├── config.d/                 # Modular config includes
│   │   └── bgo-keyboard.conf     # Keyboard-specific settings
│   ├── scripts/                  # Custom automation scripts
│   │   ├── lid-handler.sh        # Power-aware lid event handler
│   │   ├── swayidle-power-aware.sh  # Power-aware idle management
│   │   └── sway-shortcuts.sh     # Shortcut overlay menu
│   └── wallpapers/              # Background images
```

## Power Management Architecture

### Design Philosophy

The power management system uses a **three-layer approach**:

1. **systemd-logind**: Configured to **ignore** all lid events (delegates to Sway)
2. **Sway lid bindings**: Call custom scripts that check AC/battery status
3. **swayidle**: Manages idle timeouts with power-aware suspend behavior

**`★ Insight ─────────────────────────────────────`**
This architecture separates **event detection** (Sway bindswitch) from **policy decisions** (shell scripts checking power status). This allows runtime adaptation without reloading Sway configuration, and provides detailed logging for debugging.
**`─────────────────────────────────────────────────`**

### Power-Aware Behavior

#### Lid Switch (bindswitch)

**On AC Power** (plugged in):
- Close lid → Screen off only (system stays running)
- Use case: Downloads, long-running tasks, docked workflow

**On Battery**:
- Close lid → Lock screen + Full system suspend
- Use case: Maximum power savings when mobile

**On Battery with keep-awake (👁) re-enabled by hand**:
- Close lid → lock + screen off; transient user timer `lid-delayed-suspend.timer`
  suspends after 30 min if the lid is still closed and still on battery. Opening the
  lid cancels it. Log: `$XDG_RUNTIME_DIR/sway-lid-handler.log`.
- keep-awake is **cleared automatically on AC unplug** by `ac-unplug-watch.service`
  (`local_bin/.local/bin/ac-unplug-watch`, unprivileged `udevadm monitor`), so this only
  applies when you switch it back on while on battery.

**`bindswitch --locked` is mandatory.** Without it sway ignores the lid while swaylock is
up. 2026-12-07: idle lock at 12:12, lid closed on battery at 13:05, handler never ran,
laptop stayed awake ~3 h in a backpack.

**Open lid** (both modes):
- Power on display + Restore brightness

#### Idle Timeouts (swayidle)

**Timeline** (both AC and battery):
- **60s**: Dim screen to 10% (save brightness state)
- **300s** (5min): Lock screen with wallpaper
- **900s** (15min): Power off display
- **1800s** (30min): **Conditional suspend** (battery only)

**Waybar keep-awake toggle** (👁, `waybar/.config/waybar/scripts/keep-awake`, flag `$XDG_RUNTIME_DIR/keep-awake`): no dim, 5 min lock, 15 min screen-off or suspend; only lock + all screens off at 30 min. Replaces Waybar's `idle_inhibitor`, which stops every swayidle timer.

**On AC Power**:
- System stays awake even after 30min idle
- Prevents interrupting background tasks

**On Battery**:
- Full suspend after 30min idle
- Aggressive power saving

### Nvidia-Specific Configuration

#### Current Setup (Driver 575)

**Minimal Configuration Philosophy**:
- Only enable DRM kernel modesetting
- Avoid aggressive workarounds that break suspend/resume
- Keep it simple - modern drivers should "just work"

**Active Settings**:
```bash
# /etc/modprobe.d/nvidia-drm.conf
options nvidia_drm modeset=1
```

**NOT Using** (intentionally disabled):
```bash
# DON'T enable these - they can break suspend/resume
# NVreg_PreserveVideoMemoryAllocations=1  # Breaks hibernation for some
# WLR_DRM_NO_* workarounds                 # Old hacks, not needed
```

#### Nvidia Driver History & Issues

**Driver 575 Status** (Current):
- Known suspend/resume bugs affecting some systems
- Symptoms: `nvidia PM failed to suspend async: error -5`
- Workaround: Resume is working on this fresh installation
- Don't mess with working config!

**Driver 580 Status** (Future):
- Released with improved Wayland support
- ❌ Not available in Ubuntu 25.04 repositories yet
- Expected: Ubuntu 25.10 or backport
- When available: Should improve suspend/resume reliability

**Historical Context**:
- Previous config had aggressive WLR_* environment variables (lines 72-77, commented out)
- Those were old workarounds for early Wayland+Nvidia compatibility
- Modern drivers don't need them
- Lid handling was disabled during Nvidia 580 testing (Sept 2025)
- Now re-enabled with power-aware scripts

#### systemd-logind Configuration

**Required for Sway lid handling**:

File: `/etc/systemd/logind.conf.d/90-sway-lid.conf`
```ini
[Login]
HandleLidSwitch=ignore
HandleLidSwitchExternalPower=ignore
HandleLidSwitchDocked=ignore
LidSwitchIgnoreInhibited=no
```

**Installation**:
```bash
sudo cp ~/.dotfiles/system/etc/systemd/logind.conf.d/90-sway-lid.conf /etc/systemd/logind.conf.d/
sudo systemctl restart systemd-logind  # Warning: Kills graphical session!
```

**Why This Matters**:
- By default, systemd handles lid events (usually suspends)
- This conflicts with Sway's bindswitch directives
- Setting to `ignore` allows Sway to control lid behavior
- Enables power-aware logic in our custom scripts

### Script Details

#### lid-handler.sh

**Purpose**: Handle lid open/close events with AC/battery awareness

**AC Detection Methods** (in priority order):
1. `acpi -a` command (most reliable)
2. `/sys/class/power_supply/AC/online` file
3. Fallback to other AC adapter paths
4. Default to battery mode (safer)

**Logging**: `$XDG_RUNTIME_DIR/sway-lid-handler.log`

**Key Features**:
- Saves/restores brightness state
- Locks before suspend on battery
- Emergency recovery: $mod+Ctrl+b (force display on + 50% brightness)

#### swayidle-power-aware.sh

**Purpose**: Launch swayidle with conditional suspend behavior

**How It Works**:
1. Script starts swayidle with standard timeouts
2. Final timeout calls script with `--suspend-check` flag
3. Script checks AC status before suspending
4. Suspend only executes on battery

**Logging**: `$XDG_RUNTIME_DIR/swayidle-power-aware.log`

**Customization**:
Edit timeout values at top of script:
```bash
TIMEOUT_DIM=60           # Dim screen
TIMEOUT_LOCK=300         # Lock screen
TIMEOUT_SCREEN_OFF=900   # Power off display
TIMEOUT_SUSPEND=1800     # Conditional suspend
```

## Troubleshooting

### Lid Events Not Working

**Check systemd-logind configuration**:
```bash
# View current settings
loginctl show-session $(loginctl | grep $(whoami) | awk '{print $1}') | grep Handle

# Should show:
# HandleLidSwitch=ignore
# HandleLidSwitchExternalPower=ignore
```

**Check script logs**:
```bash
tail -f $XDG_RUNTIME_DIR/sway-lid-handler.log
tail -f $XDG_RUNTIME_DIR/swayidle-power-aware.log
```

**Test AC detection**:
```bash
~/.config/sway/scripts/lid-handler.sh close  # Dry run
```

### Black Screen After Resume

**Emergency recovery**:
- Press `$mod+Ctrl+b` to force display on + 50% brightness
- Or: `$mod+Shift+z` to restore display + saved brightness

**Check Nvidia driver state**:
```bash
# Nvidia modules loaded?
lsmod | grep nvidia

# Driver communicating?
nvidia-smi

# If failed, reload modules:
sudo modprobe -r nvidia_drm nvidia_modeset nvidia
sudo modprobe nvidia nvidia_modeset nvidia_drm
```

### Suspend Not Working

**Check power detection**:
```bash
# Method 1
acpi -a

# Method 2
cat /sys/class/power_supply/AC/online
```

**Force suspend test**:
```bash
systemctl suspend
```

**Check journal for errors**:
```bash
journalctl -b -u systemd-logind | grep -i lid
journalctl -b -k | grep -i nvidia
```

## Keyboard Shortcuts

### Power Management

| Shortcut | Action | Description |
|----------|--------|-------------|
| `$mod+x` | Lock screen | Immediate lock with wallpaper |
| `$mod+Shift+x` | Suspend | `sleep-guard --screen-off suspend-then-hibernate`: outputs off, sleep; if an inhibitor refuses, outputs back on + notification (see NVIDIA suspend note) |
| `$mod+Ctrl+x` | Hibernate | `sleep-guard --screen-off hibernate` |
| `$mod+Ctrl+b` | Emergency display on | Force panel on + 50% brightness |
| `$mod+Shift+z` | Restore display | Power on + restore brightness |

#### NVIDIA suspend hang workaround

On this ThinkPad P1 Gen 6 (RTX 2000 Ada, open kernel module 595.x), suspending
while the NVIDIA modeset engine is active hangs the GPU: the console loops
`nvidia-modeset: ERROR: GPU:0: Error while waiting for GPU progress` on a black
screen and requires a hard power-off (reproduced 2026-07-14 via `$mod+Shift+x`).
The stock mitigations (`nvidia-suspend/resume/hibernate` services,
`NVreg_PreserveVideoMemoryAllocations=1`, `NVreg_TemporaryFilePath=/var`) were
all already in place and did **not** prevent it. 595-open is already the
`ubuntu-drivers`-recommended/newest branch, so there is no driver fix to pull.

The reliable fix is to **DPMS-off all outputs before suspend** so the compositor
releases the GPU. Implemented in three layers:

1. **`$mod+Shift+x` keybind** — `sleep-guard --screen-off` (`output * power off`, 0.3 s, then sleep)
2. **`swayidle` `before-sleep`** (`scripts/swayidle-power-aware.sh`) — locks, then
   `swaymsg 'output * power off'` (previously powered the display *on*, which
   kept the GPU busy going into suspend).
3. **Root sleep hook** `/usr/lib/systemd/system-sleep/nvidia-dpms-off` (deployed
   from `~/.dotfiles/system/...`) — powers outputs off in `pre`, on in `post`;
   belt-and-suspenders that fires even if swayidle isn't running.

Verify a clean cycle: `journalctl -t nvidia-dpms-off -b` (expect power off/on)
and `journalctl -b -k | grep -c "waiting for GPU progress"` (expect 0).

### External Display: Mirror / Independent Workspace

**F7** toggles the laptop panel's live image on the external display. Press it
again to close only the mirror and reveal the external's existing workspace
(normally workspace **5**). **XF86Display** (the ThinkPad F7 display icon / Fn mode)
runs the same toggle. Bindings are in `config.d/display-toggle.conf`; the helper
is `scripts/display-toggle.py`. Neither mode changes output resolution, scaling,
position, existing windows, or workspace assignments.

- Requires `wl-mirror` (`sudo apt install wl-mirror`), Python 3, `swaymsg`, and
  optionally `notify-send`. Installed and tested on eldey, 2026-10-27.
- Uses `screencopy-shm` for Intel/NVIDIA compatibility, fullscreen on the external,
  and **fit** scaling: the entire 16:10 laptop image fits a 16:9 monitor with
  black side margins rather than cropping. Keyboard focus returns to the laptop.
- Mirror mode shows **everything visible on the laptop, including notifications**.
  It is a presentation convenience, not a privacy boundary. Changing the external
  workspace can hide the mirror; F7 still closes it wherever it is.
- With no active external display, the helper reports an error and changes nothing.
  With several externals, use `--output HDMI-A-1` (or another connector) explicitly.
- Only this helper's exact wl-mirror app ID + title are matched; unrelated mirror
  sessions and application windows are not closed. A runtime lock ignores repeats
  during startup. Startup errors clean up the newly launched mirror.
- Manual recovery: `~/.config/sway/scripts/display-toggle.py extend`.
  If the external is unplugged and the mirror remains on the laptop, F7 or this
  command closes it. `mirror` and `extend` are idempotent; default is `toggle`.
- Diagnostics: `$XDG_RUNTIME_DIR/display-mirror.log`.
- Tests: `python3 -m unittest discover -s tests -p 'test_display_toggle.py'` from
  the dotfiles root (mocked IPC; no desktop changes).

Live test verified the mirror fullscreen on HDMI-A-1, keyboard focus on eDP-1,
and successful return to workspace 5 with both outputs' modes/scales unchanged.

### Multi-Monitor Profiles (kanshi)

Per-location layouts are **kanshi** profiles (`kanshi/.config/kanshi/config`),
run by `kanshi.service` (`systemd/`, `WantedBy=graphical-session.target`).
kanshi applies the first profile whose outputs match exactly, then runs its
`exec` → `scripts/workspace-layout.sh <work|default>`, which replaces sway's
`workspace N output …` rules and moves already-open workspaces.

| Profile | Outputs | Workspaces |
|---|---|---|
| `laptop` | eDP-1 | all on the laptop (ws 5 too) |
| `work` | DP-2 left portrait · HDMI-A-1 centre above laptop · eDP-1 · `*` right (DisplayLink) | 5 left, 2 (work Firefox) + 8 (QGIS) centre, 4 + 6 (GIMP) + 7 (Obsidian) right, rest laptop |
| `work-dup` | same, while the centre HP's duplicate dock cable is plugged in (its HP DisplayLink output is disabled) | same as `work` |
| `work-dock` | Laptop HDMI unplugged; centre HP via DisplayLink, other screens unchanged | same as `work` |
| `other` | eDP-1 + any number of others, no positions → sway extends right | ws 5 on first external (`default`) |

- **Match the left Dell by DP-2**: the Dells can report the same serial. With
  both cables, prefer HDMI and disable the duplicate HP. Without HDMI, match
  the HP by EDID (`CN421428Y3`), not the variable DisplayLink port number.
  The remaining output is the right Dell. Identify screens with
  `swaynag -o <output> -m <output>` labels per output.
- **kanshi 1.9 syntax**: wildcard `output *` matches one output; `...output *`
  matches any number. No `kanshictl` — `systemctl --user reload kanshi` (SIGHUP).
- `exec` lines run **async, unordered** — one `exec` per profile.
- `workspace-layout.sh default` mirrors the static rules in `config`; keep in sync.
- **Scratchpads follow the profile**: at work Zathura (`$mod+z`) opens on the
  portrait Dell, the floating terminal (`$mod+Shift+Return`) on the laptop,
  every other scratchpad window on the right screen, via
  `~/.local/bin/sway-scratch` (targets file written by `workspace-layout.sh work`,
  removed by `default`). Plain `scratchpad show` can't do this — it always shows
  on the focused workspace, so a window on another screen is pulled back
  instead of hidden.
- New floating PDFs are placed there too (`for_window` → `sway-scratch --place`;
  zathura-tabs windows are tiled, so they are not matched).
- `swaymsg reload` resets output layout; `exec_always systemctl --user
  try-reload-or-restart kanshi.service` in `config` re-applies the profile.
- **`$mod+F7` Displays menu** (`~/.local/bin/sway-displays-menu`): re-apply,
  identify screens, mirror (choose target screen), arrange (wdisplays),
  **save layout as profile**, **Profiles…** (each saved profile with its
  screens, `●` active / `○` fits the connected screens → edit in nvim at its
  line, or delete with backup), **edit profiles file** (kitty + nvim, backup
  first, `reload-or-restart` kanshi on close). Esc or `Back` in a submenu
  returns to the menu above; Esc in the main menu closes. The editor is a
  floating 1400×900 kitty (`--class kanshi-profiles` → `for_window` in
  `config.d/display-toggle.conf`).
- **Runtime `for_window` via swaymsg: quote the command chain** —
  `swaymsg 'for_window [...] "floating enable, resize …"'`. Unquoted, IPC splits
  at the commas: only the first command becomes the rule and the rest run
  immediately on the FOCUSED window (hit 2026-12-02; config-file lines are fine). Profiles still switch automatically — kanshi 1.9 cannot be
  told to use a given profile.
- **Editing a layout**: Arrange → drag + Apply → Save layout as profile.
  Arranging alone is not kept (next re-apply/hotplug restores the profile).
  `scripts/kanshi-profile.py save NAME [--layout default|work] [--dry-run]`:
  an **existing** profile keeps every `output` matching rule (connector,
  descriptor, `*`) and only gets enable/position/transform/scale rewritten —
  refused if its rules don't fit the connected screens; a **new** name is
  generated (unique EDID descriptor, else connector; built-in panel by name)
  above `other`. **sway IPC reports rotation clockwise, kanshi counter-clockwise**:
  sway `90` = kanshi `270` (the tool swaps them). Global `output X … scale S`
  lines are honoured, not repeated. Backup in `~/.cache/kanshi-profile/`; on a
  kanshi config error the backup is restored. Warns when an earlier profile
  matches first. Tests: `python3 -m unittest tests/test_kanshi_profile.py`.
- **Hotplug re-match** (`kanshi-hotplug.service`, `scripts/kanshi-hotplug.sh`):
  DisplayLink screens arrive over seconds; kanshi once applied `other` with 4
  of 5 screens and never re-matched when DP-2 arrived (2026-12-02). The watcher
  subscribes to sway `output` events, waits for 3 s of quiet, and reloads
  kanshi only when the **set** of connected outputs (name+make/model/serial,
  active or not) changes — kanshi's own applies and wdisplays moves fire the
  same events, so fingerprinting positions would loop. Log: `journalctl --user -t kanshi-hotplug`.
- **Apps per place**: `assign` app → workspace (fixed), workspace → screen per
  profile in `workspace-layout.sh`. No per-profile window logic.
- **Runtime `workspace N output` rules don't work for this**: sway APPENDS them
  to the static rules in `config` (first available output wins), so they can't
  override `workspace 7 output eDP-1` (verified 2026-11-04). Instead
  `workspace-layout.sh` moves existing workspaces and writes
  `$XDG_RUNTIME_DIR/sway-workspace-outputs`; `workspace-placer.service`
  (`scripts/workspace-placer.sh`, IPC `workspace` init events) moves workspaces
  created later. Test placement with a workspace that really doesn't exist yet —
  a visible empty workspace is not destroyed.
- **Obsidian is a normal window on workspace 7** (not a scratchpad since
  2026-11-04); `$mod+Shift+o` jumps there / back.
- New place: `$mod+F7` → Arrange, then Save layout as profile (see above).

### Scratchpad Windows

Non-Neovim scratchpad windows (Obsidian, Zotero, Zathura, Cisco, terminal, LibreOffice) use **`app_id`-based** keybindings — the toggle shortcut matches the window by its `app_id` property directly, with no marks involved. The `for_window` rules handle initial placement (move to scratchpad + resize) when the window first appears.

This avoids the mark-stealing problem: Sway marks are unique, so when Electron apps (Obsidian, Zotero) spawn secondary windows with the same `app_id`, a mark-based `for_window` rule would move the mark to the new window, breaking the toggle. Using `app_id` in keybindings eliminates this failure mode.

**Obsidian app_id caveat:** the snap on native Wayland reports `app_id="md.obsidian.Obsidian"` (Electron default), not `obsidian`. Secondary windows (Settings, pop-outs) share the app_id, so both the `for_window` scratchpad rule and `sway-obsidian-toggle` exclude them with a title criterion: main window = `title="^(?!Settings - )"`, Settings dialog = `title="^Settings - "` (floats centered on the current workspace, never scratchpadded). If a new dialog type ever gets stuck in the scratchpad, add its title prefix to the exclusion.

| Shortcut | App ID | Description |
|----------|--------|-------------|
| `$mod+Shift+o` | `md.obsidian.Obsidian` | Show Obsidian app |
| `$mod+z` | `org.pwmt.zathura` (floating only) | Show Zathura PDF scratchpad; tiled directory-browsing windows are excluded |
| `$mod+g` | `org.zotero.Zotero` | Show Zotero |
| `$mod+c` | `com.cisco.secureclient.gui` | Show Cisco client |
| `$mod+Shift+Return` | `terminal_floating` | Show floating terminal |
| `$mod+Shift+d` | `^libreoffice` | Toggle LibreOffice (script-based) |
| `$mod+Ctrl+d` | `gps-detrend-picker` | Toggle the GNSS detrend picker (script-based) |
| `$mod+Ctrl+Shift+d` | `gps-detrend-picker` | Detrend picker: change station / run params |

**`gps-detrend-picker` is the one scratchpad app that takes an argument** (a
station), so `~/.local/bin/sway-detrend-picker` supplies it via rofi:

- `$mod+Ctrl+d` — window exists → show/hide it; **no window → open the menu**
- `$mod+Ctrl+Shift+d` — always the menu, to change station or run params,
  replacing any running picker (two windows sharing one `app_id` would make
  the toggle ambiguous, so the script kills the old one)

The menu offers station, `--uncert` and `--max-gap-years`, and remembers all
three in `$XDG_STATE_HOME/gps-detrend-picker/`, so the common case is two
keypresses. The station list is built from the **TOT data directory**, not
`stations.cfg`: offering one of the 196 configured stations that has no data
would only produce an error (194 have data).

Its `app_id` is pinned inside the application (`setDesktopFileName`) rather
than derived from `argv[0]`, so the binding cannot break depending on how the
program was invoked.

### Browsing a directory of PDFs

```sh
zathura-tabs /path/to/pdfs    # all PDFs, non-recursive, filename order
zathura-tabs                # PDFs in the current directory
zathura-tabs one.pdf two.pdf # explicit files, argument order
```

The launcher groups its new windows on the dedicated **`pdfs`** workspace as
Sway tabs. **Super+h/l** or **Super+Left/Right** changes document; normal Zathura
**j/k**, arrows and page keys continue to navigate within the document.
Revisit the group with `swaymsg workspace pdfs`. Use `--workspace NAME` for a
separate group; choose a dedicated workspace rather than one holding other apps.

Ordinary Zathura still follows the existing scratchpad placement rule. The
launcher identifies only its own new windows by PID, moves them to `pdfs`, and
disables floating. **Super+z** matches floating Zathura windows only, so it does
not pull the tiled browsing group into the scratchpad. Existing reader windows
are never moved by the launcher. Closing a browsing window closes that PDF tab.

For application-level tabs instead, use **`qpdfview ./*.pdf`** with
**Alt+Shift+h/l** (previous/next document) and arrows (scroll). Plain Alt+h
conflicts with qpdfview's Help menu. Settings are in the `qpdfview`
Stow package; neither alternative changes the default PDF application.

### Neovim Obsidian Windows

Neovim Obsidian windows use a **mark-based toggle pattern** via `~/.local/bin/sway-nvim-toggle`:
- First press: launches kitty terminal → `for_window` rule marks it and moves to scratchpad → script polls for the mark and runs `scratchpad show`
- Subsequent presses: detects existing mark via `jq` on `swaymsg -t get_tree` → toggles `scratchpad show`

Marks are safe here because each mode launches kitty with a unique `app_id` — no secondary-window ambiguity.

**Each mode gets its own mark** for independent toggle:

| Shortcut | Mode | Mark | App ID | Description |
|----------|------|------|--------|-------------|
| `$mod+n` | today | `nvim_today` | `nvim_obsidiantoday` | Daily note |
| `$mod+Shift+n` | new | `nvim_new` | `nvim_obsidiannew` | New note |
| `$mod+i` | quick | `nvim_quick` | `nvim_quick` | Quick switch |
| `$mod+Shift+i` | template | `nvim_quick` | `nvim_quick` | New from template |
| `$mod+o` | — | all nvim_* | — | Show any nvim window |

**Dependencies**: `jq` (for reliable mark detection in sway tree JSON).

**History**: Previously all three nvim app IDs shared mark `"quick"`, requiring `$mod+o` to bring any forward. Separated into distinct marks (2026-03-27) for direct toggle via launch keys. Non-nvim scratchpad windows switched from marks to `app_id` keybindings (2026-03-27) to fix mark-stealing by secondary Electron windows.

### Other Key Bindings

See `config` file for complete list, or press `$mod+/` for interactive shortcut overlay.

## References

### Related Documentation

- **Main dotfiles**: `~/.dotfiles/CLAUDE.md`
- **System setup**: `~/.dotfiles/system/CLAUDE.md`
- **Nvidia config**: `~/.dotfiles/system/etc/modprobe.d/nvidia-drm.conf`
- **logind override**: `~/.dotfiles/system/etc/systemd/logind.conf.d/90-sway-lid.conf`

### Obsidian Notes

- **Nvidia 580 analysis**: `~/notes/bgovault/2.Areas/Linux/1772927204-nvidia-580-driver-analysis.md`
- **Nvidia driver config**: `~/notes/bgovault/2.Areas/Linux/1755609432-nvidia-driver-config.md`
- **Sway display bindings**: `~/notes/bgovault/2.Areas/Linux/1755776355-sway-bindsym-display.md`

### External Resources

- [Sway Wiki - Systemd Integration](https://github.com/swaywm/sway/wiki/Systemd-integration)
- [Nvidia Suspend Fix](https://gist.github.com/bmcbm/375f14eaa17f88756b4bdbbebbcfd029)
- [swayidle GitHub](https://github.com/swaywm/swayidle)

## Development Notes

### Making Changes

**Edit source files in dotfiles repo**, not deployed locations:
```bash
# Edit config
vim ~/.dotfiles/sway/.config/sway/config

# Deploy with stow
cd ~/.dotfiles
stow sway

# Test without applying
sway -C ~/.config/sway/config

# Reload live session
swaymsg reload
```

### Adding New Scripts

```bash
# Create script
vim ~/.dotfiles/sway/.config/sway/scripts/new-script.sh

# Make executable
chmod +x ~/.dotfiles/sway/.config/sway/scripts/new-script.sh

# Deploy
stow sway

# Use in config
bindsym $mod+key exec ~/.config/sway/scripts/new-script.sh
```

### Testing Power-Aware Behavior

**Test AC detection**:
```bash
# Should detect current power state
~/.config/sway/scripts/lid-handler.sh close
# Check log for "on AC power" or "on battery"
tail $XDG_RUNTIME_DIR/sway-lid-handler.log
```

**Test lid handling**:
1. On AC: Close lid → Screen should turn off, system stays running
2. On battery: Close lid → Screen off + suspend should trigger
3. Open lid: Display should restore

**Monitor swayidle**:
```bash
# Watch idle state changes
tail -f $XDG_RUNTIME_DIR/swayidle-power-aware.log
```

## Known Limitations

1. **Nvidia 575 driver**: Occasional suspend/resume glitches
   - Workaround: Emergency display restore shortcuts
   - Fix: Wait for driver 580 in Ubuntu repos

2. **Docked detection**: Wayland can't distinguish DPMS-off from disabled outputs
   - Impact: HandleLidSwitchDocked may not work as expected
   - Solution: Use AC power detection instead

3. **swayidle restart**: Script kills existing swayidle on launch
   - Impact: Brief gap in idle monitoring during config reload
   - Acceptable: Only happens on `exec_always` triggers

## Smart Shortcut System

Self-documenting keybindings that generate searchable rofi menus via `sway-shortcuts.sh`.

### Comment Format

Keybindings are annotated with structured comments immediately before the `bindsym` line:

```
## Category // Description // Icon ##
bindsym $mod+key command
```

**Examples from config:**
```
## Power // Force panel on and set 50% brightness // 💡 ##
## Media // Decrease screen brightness // 🔅 ##
## Media // Increase volume // 🔊 ##
```

### How It Works (`scripts/sway-shortcuts.sh`)

1. Collects bindings from `swaymsg -t get_bindings` (live) or config file (fallback)
2. Parses smart comments to extract Category, Description, and Icon
3. Joins bindings with their descriptions
4. Sorts by category and description
5. Displays via rofi with fuzzy search (or `less` if rofi unavailable)

**Features:**
- Supports line-before and inline comment formats
- Normalizes modifier display (Mod4→Super, Mod1→Alt, Control→Ctrl)
- Groups by category with bold headers
- Icons displayed before descriptions
- Optional detail view showing underlying command (`--detail` flag)
- Flags: `--include-xf86`, `--include-bindcode`, `--desc-required`, `--debug`

## Future Improvements

- [ ] Add configurable timeouts via environment variables or config file
- [ ] Implement battery percentage thresholds (aggressive suspend at <20%)
- [ ] Add notification before auto-suspend (with cancel option)
- [ ] Test Nvidia 580 driver when available in Ubuntu 25.04
- [ ] Consider elogind vs systemd-logind for non-systemd setups

## Cross-References

| File | Content |
|------|---------|
| `system/CLAUDE.md` | GPU/NVIDIA configuration, hardware fixes |
| `local_bin/CLAUDE.md` | `sway-shortcuts.sh` and other sway-integrated scripts |
| `waybar/CLAUDE.md` | Status bar modules and custom scripts |
| `claude-code/CLAUDE.md` | Notification hooks (Mako integration via D-Bus) |
| `systemd/CLAUDE.md` | User services that run under the sway session |
| `PLAYBOOK_GUIDE.md` | Setup recipes for desktop profiles that include sway |
| `STOW_ORDER.md` | Stow deployment (sway is independent, no ordering needed) |

---

*Last reviewed: 2026-04-11*
