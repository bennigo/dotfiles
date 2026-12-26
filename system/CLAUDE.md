# System Installation and Configuration

System-level configs, hardware setup, credential management, and installation procedures
for the dotfiles repository. For general repository usage, see the main `CLAUDE.md`.

## System Environment

- **Hardware**: ThinkPad P1 Gen 6
- **OS**: Linux (Ubuntu 26.04 LTS "Resolute Ringtail"), kernel 6.17.0-22-generic, x86_64
- **GPU**: NVIDIA RTX 2000 Ada (8GB VRAM) with open kernel drivers (nvidia-driver-595-open)
- **Thunderbolt**: Intel Maple Ridge TB4 controller
- **Package managers**: apt, snap, flatpak

## Directory Structure

- **`/etc/`**: System configuration files (fstab, hosts, modprobe.d, systemd services)
- **`/usr/share/wayland-sessions/`**: Desktop session files
- **`scripts/`**: System management and automation scripts
- **`holuhraun/`**: Setup scripts and settings for the home server, see `holuhraun/README.md`
- **`install.txt`**: Complete installation procedures

## System-Level Fixes

### Power Management

**Files**:
- `etc/UPower/UPower.conf` — critical battery action
- `etc/udev/rules.d/99-lid-ac-suspend.rules` — AC-unplug + lid-closed suspend
- `local_bin/.local/bin/lid-ac-suspend-check` — helper called by udev rule

**Critical battery (hibernate at 10%)**:
- `PercentageAction=10.0` — triggers at 10%, not 2%
- `CriticalPowerAction=Hibernate` — a suspended laptop keeps draining, so `Suspend` here let the battery run out on long trips

**Lid closed while on AC, then charger unplugged**:
- The `lid-handler.sh` only fires on lid events, not power-state changes
- The udev rule fires on AC disconnect, checks `/proc/acpi/button/lid/*/state`, suspends if closed

**Deploy after reinstall**:
```bash
sudo mkdir -p /etc/UPower
sudo cp etc/UPower/UPower.conf /etc/UPower/UPower.conf
sudo cp etc/udev/rules.d/99-lid-ac-suspend.rules /etc/udev/rules.d/
sudo cp ~/.local/bin/lid-ac-suspend-check /usr/local/bin/
sudo chmod +x /usr/local/bin/lid-ac-suspend-check
sudo systemctl restart upower
sudo udevadm control --reload-rules
```

### NVIDIA Suspend jump_label Panic — FIXED in driver 595.71.05 (2026-06-18)

**Current driver**: `nvidia-driver-595-open` 595.71.05-0ubuntu0.26.04.1 (loaded module 595.71.05).
**GRUB_DEFAULT**: re-pinned to **7.0.0-22-generic** (2026-06-18) now that the panic is fixed.
Backup of the prior value: `/etc/default/grub.bak.before-7022-pin`.

The old jump_label panic (kernel BUG at `jump_label.c:73`, `nvkms_kthread_q_callback+0x8e`
in `nvidia_modeset.ko` during `freeze_processes()` on suspend) was **NOT a kernel regression
to wait out** — root cause was NVIDIA's DKMS build skipping objtool's NOP→JMP conversion
(NVIDIA open-gpu-kernel-modules issue #1095, `build-problem`). **The fix shipped inside the
driver package 595.71.05**, which is installed. Ubuntu bug 2150356 is still New/untriaged but
moot. Verified 2026-06-18: booted 7.0.0-22, `PM: suspend entry → suspend exit` clean, zero
`jump_label`/`kernel BUG`/panic in any journal boot, no `/var/crash` dumps.

There is **no pending kernel patch to monitor** — the kernel revert plan is obsolete.

GRUB now boots 7.0.0-22 by default. To fall back to 6.17 for one boot if ever needed:
`sudo grub-reboot "Advanced options for Ubuntu>Ubuntu, with Linux 6.17.0-22-generic"`.

### Touchpad Immediate-Wake on s2idle (suspend exits ~3s after entry)

**File**: `etc/udev/rules.d/90-disable-touchpad-wakeup.rules`

Separate bug from the jump_label panic above (do not conflate). On 7.0.0-x the ELAN I2C
touchpad (`i2c-ELAN0686:00`, IRQ 56) is armed as a wakeup source and fires an interrupt the
instant s2idle is reached → suspend exits ~3 seconds later. Diagnose after a failed suspend:
`cat /sys/power/pm_wakeup_irq` (→ 56) then map via `/proc/interrupts` (→ ELAN0686).

The udev rule sets `power/wakeup=disabled` on the touchpad. LID (lid-open) and SLPB (power
button) stay armed, so intended wake paths are unaffected. Reverting the kernel does NOT
reliably fix this — it's an ACPI/PCIe wakeup-flag issue, not the jump_label path.

**Deploy after reinstall**:
```bash
sudo cp etc/udev/rules.d/90-disable-touchpad-wakeup.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
echo disabled | sudo tee /sys/bus/i2c/devices/i2c-ELAN0686:00/power/wakeup
```

### Suspend-Failure Desktop Notifier (NFS/receivers blocks the freezer)

**Files**: `usr/local/bin/suspend-failed-notify`,
`etc/systemd/system/suspend-failed-notify.service`,
`etc/systemd/system/systemd-suspend.service.d/onfailure.conf`

Suspend can silently fail and leave the laptop **awake in the bag**. Root cause seen
2026-07-09: `receivers` (GPS processing) had threads in uninterruptible `D` state on
an NFS read (`ananas`/`granit` under `/mnt_data/*`) — `io_schedule -> filemap_read`.
The kernel freezer cannot stop D-state I/O, so after a 20s timeout suspend aborts with
*"Failed to put system to sleep. System resumed again: Device or resource busy"* and
`systemd-suspend.service` exits `1/FAILURE`. Diagnose:
`journalctl -k -b | grep -i 'refusing to freeze'`.

Rather than force sleep (risking GPS read errors), a drop-in wires
`OnFailure=suspend-failed-notify.service` onto `systemd-suspend.service`. On failure it
fires a **critical Mako notification** ("⚠ Suspend FAILED — laptop is still AWAKE") into
each active user session via `runuser … env DBUS_SESSION_BUS_ADDRESS=/run/user/<uid>/bus
notify-send`. So a failed suspend is now loud instead of silent.

Deployed by Ansible `system_files` role (tags: `suspend`,`notify`). Manual deploy:
```bash
sudo install -m0755 system/usr/local/bin/suspend-failed-notify /usr/local/bin/
sudo install -m0644 system/etc/systemd/system/suspend-failed-notify.service /etc/systemd/system/
sudo install -d /etc/systemd/system/systemd-suspend.service.d
sudo install -m0644 system/etc/systemd/system/systemd-suspend.service.d/onfailure.conf /etc/systemd/system/systemd-suspend.service.d/
sudo systemctl daemon-reload
sudo systemctl start suspend-failed-notify.service   # test the popup
```

**Prevention (fail-fast NFS)**: the `/mnt_data/*` NFS mounts in `etc/fstab` (and the
Ansible `base` blockinfile) carry `soft,timeo=50,retrans=2`. A stalled NFS op now
returns `EIO` after ~15s (under the 20s freezer window) instead of parking a task in
D-state, so suspend can complete. Trade-off: GPS jobs may see read/write errors during
a genuine network stall (accepted; the mounts are read-dominated, `rawgpsdata` is `ro`).
Note: `soft`/`hard` can't be toggled by remount — already-mounted shares keep their old
behavior until they idle-unmount (automount) or a reboot.

### Hibernation (suspend-then-hibernate)
Only `s2idle` exists on this laptop (no S3), so sleep keeps draining the battery. All sleep paths
(`$mod+Shift+x`, lid, idle, `lid-ac-suspend-check`, `herdr-powermenu`) use `suspend-then-hibernate`:
hibernate after 2 h, and on AC the countdown only starts once the charger is unplugged.
`$mod+Ctrl+x` hibernates immediately.

**Files**:
- `/swap.img` is 72 GB (RAM is 64 GB); `/etc/default/grub` has `resume=UUID=<root> resume_offset=<n>`; `/etc/initramfs-tools/conf.d/resume` has `RESUME=UUID=<root>`
- `etc/systemd/sleep.conf.d/50-hibernate.conf` — `HibernateDelaySec=2h`, `HibernateOnACPower=no`
- `etc/polkit-1/rules.d/85-allow-hibernate.rules` — overrides Ubuntu's deny, as the lid and idle scripts run `systemctl` unprivileged
- `usr/lib/systemd/system-sleep/gpsplot-stop` — stops gpsplot jobs before sleep: one stuck on NFS (D state) makes the freezer fail after 20 s and hibernate returns "Device or resource busy"

**NVIDIA hook (required)**: `nvidia-suspend-then-hibernate.service` ships *disabled*. Without it the
driver gets no `suspend` write to `/proc/driver/nvidia/suspend`, `nv_pmops_suspend` returns -5 and every
suspend-then-hibernate fails in seconds ("Failed to put system to sleep … Input/output error"). swayidle
does not retry, so on 2026-11-10 the laptop stayed awake on battery until it ran down. Fix:
`sudo systemctl enable nvidia-suspend-then-hibernate.service` (also done by the Ansible `nvidia` role).
Check: `ls /etc/systemd/system/systemd-suspend-then-hibernate.service.wants/` lists it.

**`SuspendEstimationSec=2h` (required)**: with `HibernateDelaySec` set, systemd wakes every
`SuspendEstimationSec` (default 1h) to measure the battery, then suspends again. NVIDIA's
`system-sleep/nvidia` hook writes `resume` on that wake but only re-arms for `pre:hibernate`, so the
re-suspend fails (-5) and the laptop stays awake (2026-11-11: awake 01:19–02:23, then battery empty).
Matching the two values makes the first wake the hibernate.

**UPower thresholds must descend** (`Low > Critical > Action`), or UPower silently uses the defaults
(action at 2%). `Critical=5, Action=10` did exactly that; now 20/12/10.

**Fan in s2idle**: the EC controls the fan, so a machine suspended while hot keeps the fan running
until it cools, even at ~99% hardware sleep (`/sys/power/suspend_stats/last_hw_sleep`).

**Verified 2026-11-11/12** (battery, lid open, swayidle timeout): suspend 23:48 → hibernate 01:48,
no wakes between → resume 07:33. 75% → 68% (~5.6 Wh) over 7¾ h; estimated ~1.3 W in s2idle and
~0.5 W hibernated. `BAT0: Failed to update battery discharge rate … out of range` at the 2 h wake is
harmless (drain too small to compute, so the fixed delay is used). Not yet exercised: the UPower
10% hibernate action.
Check a night with: `journalctl --since yesterday -o short-iso | grep -E "suspend entry|hibernation (entry|exit)|sleep operation"`.

**Block inhibitors refuse every sleep path, silently** (2026-11-20): `apt` holds a logind *block*
inhibitor ("APT is installing or removing packages") while dpkg runs, including while it waits at a
debconf prompt. One unanswered prompt held it 10:09–17:51. `$mod+Shift+x`, the lid script and
UPower's 10% `Hibernate` were all refused (`sudo` does not override inhibitors), and the battery ran
from 63% to 0% with the lid closed. Two safeguards:
- **`sleep-guard`** (`local_bin`, also `/usr/local/bin` for root): every caller (sway keys,
  swayidle, `lid-handler.sh`, `lid-ac-suspend-check`, `herdr-powermenu`) sleeps through it. On
  refusal it logs to `-t sleep-guard`, sends a critical mako notification naming the blocker (as
  root to every session bus) and, with `--screen-off`, turns the outputs back on.
  "Action … already in progress" is **not** a refusal: it is only logged, with rc 0. It happens at
  the 2 h estimation wake when AC was unplugged during sleep: udev runs `lid-ac-suspend-check`
  seconds before `systemd-sleep` hibernates. That gave false "Svefni hafnað" alerts on
  2026-11-24/25. `lid-ac-suspend-check` now also skips while a `systemd-{suspend,hibernate,
  suspend-then-hibernate}.service` is `activating`. These are oneshots, so `is-active` misses them.
- **`battery-guard`** (`battery-guard.timer`, every minute, `ConditionACPower=false`): at ≤5% while
  discharging it runs `systemctl hibernate --check-inhibitors=no`. Cooldown is 10 min after a
  trigger. Test with `BATTERY_GUARD_DRY_RUN=1 BATTERY_GUARD_STATUS=Discharging BATTERY_GUARD_PCT=100 battery-guard`.

See who blocks: `systemd-inhibit --list --mode=block`.

**If `/swap.img` is ever recreated, `resume_offset` changes**: `sudo filefrag -v /swap.img` (first physical offset of extent 0), update GRUB, `sudo update-grub`.

**Deploy after reinstall**: Ansible does the files below (`system_files` role, tag `power`, laptops only)
and the NVIDIA hooks (`nvidia` role). Swap and GRUB stay manual (as above, then `sudo update-initramfs -u`).
By hand:
```bash
sudo install -d /etc/systemd/sleep.conf.d
sudo install -m0644 etc/systemd/sleep.conf.d/50-hibernate.conf /etc/systemd/sleep.conf.d/
sudo install -m0644 etc/polkit-1/rules.d/85-allow-hibernate.rules /etc/polkit-1/rules.d/
sudo install -m0755 usr/lib/systemd/system-sleep/gpsplot-stop /usr/lib/systemd/system-sleep/
```

### Thunderbolt 4 Resume Fix
**File**: `usr/lib/systemd/system-sleep/thunderbolt-fix`

Fixes Intel Maple Ridge Thunderbolt 4 D3cold hang post-resume on ThinkPad P1 Gen 6.
Removes and rescans PCI bridge `0000:20:00.0` as a systemd sleep hook.

### Bluetooth CNVi Power Issue (Runtime PM)
**Files**: `etc/udev/rules.d/99-tb4-xhci-pm.rules`

The Intel CNVi Bluetooth companion (attached to USB port 1-10 on xHCI 00:14.0) can become
permanently wedged in D3cold, requiring a **cold boot** to recover. The trigger is the
**TB4 xHCI controller (57:00.0, 8086:1138)** failing to resume from runtime D3cold with
`USBSTS 0x401`, which causes cascading PCI power transitions that briefly wake the CNVi
companion — followed by hundreds of failed enumeration attempts (`-71` protocol errors).

The `thunderbolt-fix` handles S3 suspend/resume, but this is a **runtime PM** issue.
The udev rule sets `power/control=on` on the TB4 USB controller to prevent it from
entering runtime suspend entirely.

**Symptoms**: `bluetoothctl show` says "No default controller available", no `hci0`
in `/sys/class/bluetooth/`, `CNVI_SCU_SEQ_DATA_DW9: 0x0` in dmesg.

**Recovery**: Cold boot. No runtime fix exists — the CNVi companion must
power-cycle. Toggling ThinkPad ACPI (`/proc/acpi/ibm/bluetooth`) or reloading
btusb/btintel modules will not help once the device is in this state.

**Deploy after reinstall**:
```bash
sudo cp etc/udev/rules.d/99-tb4-xhci-pm.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
```

### Bluetooth LE Audio (LC3 earbuds — e.g. JBL Tour Pro 3)
**Config**: `/etc/bluetooth/main.conf` — `Experimental = true` + `KernelExperimental = true`
**Ansible**: `roles/hardware/laptop` (tag `bluetooth`)

LE-Audio earbuds pair over BLE (Google Fast Pair) and expose **no classic A2DP
profile** unless BlueZ experimental features are enabled — so PipeWire has no audio
sink and there is no sound. Enabling the two flags (and restarting `bluetooth`)
lets the device negotiate audio.

If a bud was previously bonded LE-only you may see `br-connection-key-missing` on
connect — the classic link key is broken. Fix by re-pairing fresh:
```bash
bluetoothctl remove <MAC>           # drop the stale LE-only bond
# put earbuds in pairing mode (hold case button until LED blinks),
# disconnect them from any phone (multipoint steals the classic link)
bluetoothctl --timeout 30 scan on &
bluetoothctl pair <MAC>; bluetoothctl trust <MAC>; bluetoothctl connect <MAC>
wpctl status | grep -i bluez        # expect Active Profile: a2dp-sink
```

### Login / Boot Performance (SSSD removal + NFS automount)
**Ansible**: `roles/base` (tags `sssd`, `auth`, `filesystem`)

Two latent issues on fresh Ubuntu installs, both fixed in Ansible:

1. **SSSD lockout / slow prompt** — Ubuntu ships `sssd` + `libpam-sss` + `libnss-sss`
   pre-installed, wiring `sss` into NSS (`nsswitch.conf`) and PAM (`common-auth`).
   With no `/etc/sssd/sssd.conf` (not domain-joined) every login/lookup hits the
   dead SSSD socket and **times out ~30s** → `swaylock` can't unlock (forced reboot)
   and the shell prompt is delayed after boot. Fix: purge the sss packages
   (auto-cleans PAM via pam-auth-update) and strip `sss` from `nsswitch.conf`.
   Local `files` users don't need it.
2. **NFS mounts block boot** — the vedur.is `/mnt_data/*` NFS shares must use
   `nofail,_netdev,x-systemd.automount,x-systemd.mount-timeout=10` (NOT `nfs
   defaults`). Otherwise each blocks boot ~25s when off the network/VPN. Automount
   mounts them on first access instead. The VPN is never up at boot, so every
   vedur.is share (incl. `/mnt/rekd01_gps`) must have `x-systemd.automount`.
3. **Automount killed by the start limit** (2026-11-21) — `gpsplot-rtk-map` ran
   right after login, before the VPN, and touched `/mnt_data/gps` many times in a
   second; each mount failed on DNS, systemd hit 5 starts/10 s and failed
   `mnt_data-gps.automount` (`mount-start-limit-hit`), leaving an empty directory
   for the rest of the boot. Fix: prefix drop-in
   `etc/systemd/system/mnt_data-.mount.d/10-no-start-limit.conf`
   (`StartLimitIntervalSec=0` for every `mnt_data-*.mount`). Recover by hand:
   `sudo systemctl reset-failed <x>.automount <x>.mount && sudo systemctl start <x>.automount`.
   Check: `systemctl list-units --all --type=automount | grep -v waiting`.

Manual re-apply (if a reinstall restores defaults):
```bash
sudo apt purge -y 'sssd*' libpam-sss libnss-sss
sudo sed -i -E 's/[[:space:]]+sss\b//g' /etc/nsswitch.conf
# ensure /mnt_data/* fstab lines use nofail,_netdev,x-systemd.automount,...
sudo systemctl daemon-reload
```

### Cisco VPN Local Route Fix
**Files**: `etc/NetworkManager/dispatcher.d/99-fix-vpn-local-routes`,
`etc/systemd/system/vpn-route-fix-watchdog.{service,timer}`

Bypasses Cisco AnyConnect VPN hijacking of local subnet routes. Uses policy routing (table 200)
+ whole-subnet iptables RETURN rules for **every** physical interface with IPv4 (wifi plus any
bench-eth subnet such as `gps-receiver-lab`); the per-IP `LOCAL_DEVICES` list is kept for
compatibility. Auto-retries to survive vpnagentd chain rebuilds.

**Keep the watchdog timer at 30s.** The old figure of "~9,576 chain rebuilds per boot (~100/hour)"
was counted from the old always-on log line, so it counted watchdog runs, not repairs. Measured
2026-11-17 with repair-only logging (Cisco 5.1.21, steady tunnel): **0 repairs in ~3¼ h /
~390 runs**. Rebuilds that strip the bypass seem to come in bursts (reconnect, network change,
resume), not continuously. The 30 s poll is kept because it now costs <1 s and is silent, and it
bounds a LAN outage after such a burst to 30 s. Re-check over days with
`journalctl -t vpn-route-fix --since "-3days" | grep restored` before changing it.

What *was* wasteful (fixed 2026-09-20): the timer invoked the script with the `vpn-up` action,
which runs a 5x/3s retry loop — 12+ seconds of wall clock, plus 5 journal lines, every 30 seconds
(~14k log entries/day; a large part of why the journal had reached 4 GB). The timer now passes a
`watchdog` action that does a **single quiet pass**, and `apply_fixes()` only logs when the rules
actually needed changing. The 5x retry loop still runs for real NetworkManager `vpn-up` events,
where the post-connect rebuild burst makes it worthwhile.

**That fix never reached the machine until 2026-11-17.** The multi-interface version had been
edited directly in `/etc` (2026-05-12, never committed), and the quiet repo version was never
installed, so `/etc` kept logging ~560 lines/hour and the unit still passed `vpn-up`. The two were
merged (multi-interface + quiet `watchdog`, log line now says how many rules were restored) and
deployed. Edit the repo copy and install it; never edit `/etc` in place. Check for drift with
`diff system/etc/NetworkManager/dispatcher.d/99-fix-vpn-local-routes /etc/NetworkManager/dispatcher.d/`.

**Tailscale (2026-12-24).** Cisco's DROP also blocked `tailscale0`, so SSH from the phone timed out whenever
the VPN was up, while `tailscale ping` still worked (it doesn't go through the interface). The script now also
adds RETURN rules for `100.64.0.0/10` on `tailscale0`; `ufw` still applies.

Verify the change is behaving:
```bash
# should produce NO output when the rules are already correct
sudo journalctl -t vpn-route-fix --since "-10min"
```

### Cisco VPN DNS Death-Spiral Fix

**Manual recovery guide**: [DNS-RECOVERY.md](DNS-RECOVERY.md) — diagnosis,
public-DNS emergency activation, restoring managed DNS, and the 2026-10-27 incident.
**Emergency file**: `etc/resolv.conf.contingency` (installed as
`/etc/resolv.conf.contingency`; use only temporarily with the VPN disconnected).
On 2026-10-27 **and again 2026-10-28**, a VPN drop (10-28: gateway "Max time
exceeded") made Cisco restart systemd-resolved, whose sandboxed startup then hung on
the now-dead NFS mounts (D-state `rpc_wait_bit_killable`, 15 s start timeout, ~21 min
outage). `resolv-fallback` now auto-retires the contingency file once resolved is
healthy — on 10-28 the manual restore step was forgotten and left public-only DNS for
18 h. Root-cause mitigation (applied 2026-10-29): `x-systemd.idle-timeout=600` on
every NFS automount in `etc/fstab`, so idle shares can't block resolved. See
DNS-RECOVERY.md.

**Files**: `usr/local/bin/resolv-fallback`,
`etc/systemd/system/resolv-fallback.{service,path,timer}`

Cisco AnyConnect writes `/etc/resolv.conf` directly with **only** the VPN-internal DNS
(`10.170.255.230/240`) and, on an ungraceful death (crash, sleep/wake, network drop),
never restores it — leaving unreachable nameservers and no fallback, so every lookup
stalls ("DNS death-spiral"). systemd-resolved's split-DNS model can't help because
AnyConnect bypasses it (writes the file directly, never registers `vedur.is` DNS).

`resolv-fallback` heals it: while the tunnel is **up** it does nothing (AnyConnect owns
the file and its DNS works — fighting `vpnagentd`, which re-asserts the file within a
second, only causes churn). When the tunnel is **down** (no `cscotun0` carrier) it makes
`1.1.1.1` the **first** nameserver so lookups succeed immediately regardless of stale VPN
entries. With the tunnel down it also **retires the emergency contingency file**
(header `# EMERGENCY ONLY`) by restoring the stub symlink — only when resolved is
active *and* `dig @127.0.0.53 example.com` returns an address (dig prints its errors on
stdout, so the match is on an IPv4 answer). Idempotent. Driven by **both**:
- `resolv-fallback.path` — `PathModified=/etc/resolv.conf`, instant reaction when the file
  is rewritten (e.g. NM rewrites it on the drop).
- `resolv-fallback.timer` — every **5min** (was 30s until 2026-09-20; `.path` is the real
  trigger, so this only has to cover a *silent* tunnel death where nothing rewrites the file).
  The 5min source was never deployed — `/etc` still ran 30s until 2026-10-29. After any
  edit here, `diff` the source against `/etc` (or run the ansible `dns` tag).

Deployed by Ansible `system_files` role (tags: `vpn`,`dns`). Manual deploy:
```bash
sudo install -m0755 system/usr/local/bin/resolv-fallback /usr/local/bin/
sudo install -m0644 system/etc/systemd/system/resolv-fallback.{service,path,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now resolv-fallback.path resolv-fallback.timer
```
Note: `systemd-resolved` "start operation timed out" loops are **not** a harmless boot
race. Twice (2026-10-27/28) they followed a VPN drop and were the NFS-mount hang above;
`systemctl restart` does not help while the mounts are dead. See DNS-RECOVERY.md.

### GDAL pinned to Ubuntu (pgdg mismatch with QGIS)

**File**: `etc/apt/preferences.d/gdal-ubuntu` (Pin-Priority -1 for GDAL from `o=apt.postgresql.org`)

pgdg ships a newer GDAL (3.13, `libgdal39`) than Ubuntu (3.12, `libgdal38`), so
`apt full-upgrade` silently moved the **single-instance** packages (`gdal-plugins`,
`python3-gdal`, `gdal-bin`, `gdal-data`, `libgdal-dev`) to 3.13. QGIS/GRASS/mapnik/OpenCV
are built against Ubuntu's 3.12, so QGIS loaded 3.13 plugins/bindings into a 3.12 library:
`ERROR 1: NUMPY driver was compiled against GDAL 3.13, but the current library version is 3.12`.
The two *libraries* can coexist; the shared packages cannot. Nothing needed 3.13 (PostGIS
is not installed). Fixed 2026-11-04: pin + downgrade to `3.12.2+dfsg-1build2`, `libgdal39`
removed. PostgreSQL 18, libpq, GEOS 3.14, PROJ 9.8 stay on pgdg (backward compatible).
Need GDAL 3.13 for development → project env (uv/pip wheels, pixi), not system packages.

```bash
sudo install -m0644 system/etc/apt/preferences.d/gdal-ubuntu /etc/apt/preferences.d/
qgis_process --version | grep GDAL     # compiled/running against the same 3.12.x
```

## Memory Pressure Guards (2026-09-20 hard freeze)

**What happened.** The machine hard-wedged for ~3 hours and had to be power-cycled.
Reconstructed from the previous boot's journal and sysstat:

| Time | Event |
|---|---|
| 13:16:58 | Resumed from suspend; `nvidia-uvm-reload.service` failed (`nvidia_uvm is in use`) |
| 13:18:04 | Swap already exhausted — `Free swap = 205864kB` of 8.4 GB |
| 13:35:45 | Kernel OOM killer: 2× `chrome` |
| 13:41:23 | Last sysstat sample: **0.14% idle, 89% kernel time** — reclaim storm |
| 13:41:24 | Kernel OOM killer: `spotify` + `chrome`. journald journal corrupted |
| 13:46:42 | `systemd-udevd` / `systemd-journald` / `snapd` all **watchdog timeout** (3–5 min) |
| 13:47:11 | `nfs: server granit.vedur.is not responding` → **log ends** |
| 16:46:42 | Boot (hard power-off). EXT4 orphan cleanup, journal unclean |

sysstat collected **no samples at all** between 13:41 and the 16:46 reboot.

**Root cause: total memory exhaustion, not a hardware fault.** At the OOM moment the kernel
reported ~58 GB anonymous memory, `all_unreclaimable? yes`, and `Free swap = 88kB` of 8.4 GB.
The I/O "stalls" were a *symptom*: `jbd2/nvme0n1p2`, `postgres`, `syncthing`, `zotero-bin` and
`chrome` were all blocked >122 s in D-state because every allocation had to enter direct reclaim.
NVMe showed zero I/O errors, resets or AER events.

**What ate it** (RSS aggregated by process name at the OOM dump):

| RSS | Procs | Process |
|---:|---:|---|
| **41.7 GB** | **112** | **`node`** |
| 8.5 GB | 12 | `obsidian` |
| 4.8 GB | 8 | `pi` |
| 3.6 GB | 14 | `claude` |
| 3.0 GB | 6 | `firefox` |
| 1.9 GB | 18 | `nvim` |
| 1.9 GB | 33 | `chrome` |
| 0.9 GB | 114 | `Isolated Web Co` |

The `node` total is **MCP-server and agent-session sprawl**, not one runaway process: 12 MCP
servers are defined in `claude-code/.mcp.json` (7 of them `postgres-*`), and every Claude Code /
pi session spawns its own complete set. 6-7 concurrent sessions × ~12 servers ≈ 72-84 processes.
This accumulated over a **7-day uptime** (boot ran Sep 13 → Sep 20).

**Guards added** — see the files for full rationale:

| File | Effect |
|---|---|
| `etc/systemd/system/user-.slice.d/50-memory-guard.conf` | `MemoryHigh=46G` throttles + reclaims early (kernel-enforced, so it works even when userspace — including `systemd-oomd` — is too starved to run); `MemoryMax=54G` makes the *cgroup* OOM killer pick one victim instead of freeezing the desktop |
| `etc/sysctl.d/99-swappiness.conf` | `vm.swappiness=60` (was 10). With zswap enabled a low swappiness is self-defeating — the kernel OOM-kills instead of compressing cold pages into the zswap pool |
| `etc/sysctl.d/10-memory-headroom.conf` | `vm.min_free_kbytes=262144` (was ~66 MB) so kswapd starts reclaiming *before* allocation paths stall |
| `etc/sysstat/sysstat` | `SADC_OPTIONS="-S DISK,MEM"` (was `-S DISK`). With DISK only there was **no memory history**, which is why this incident had to be reconstructed from OOM dumps |

Deployed by the Ansible `system_files` role (tag: `memory`). Manual apply:
```bash
sudo install -Dm0644 system/etc/systemd/system/user-.slice.d/50-memory-guard.conf \
    /etc/systemd/system/user-.slice.d/50-memory-guard.conf
sudo install -m0644 system/etc/sysctl.d/{10-memory-headroom,99-swappiness}.conf /etc/sysctl.d/
sudo install -m0644 system/etc/sysstat/sysstat /etc/sysstat/sysstat
sudo sysctl --system && sudo systemctl daemon-reload
# push onto the live slice too (drop-ins only affect slices started after a reload)
sudo systemctl set-property user-1000.slice MemoryHigh=46G MemoryMax=54G
```

**Recommended follow-ups:**

- ~~Enlarge swap.~~ **DONE 2026-09-20** — `/swap.img` resized 8 GB → **32 GB**
  (`swapoff` → `fallocate -l 32G` → `chmod 600` → `mkswap` → `swapon`). `/etc/fstab` was
  already path-based (`/swap.img none swap sw 0 0`), so it re-activates on boot via the
  generated `swap.img.swap` unit — verified active. No fstab change needed.

  This is worth more than it looks, because **cgroup v2 `memory.max` does NOT include swap**
  (verified: a scope with `MemoryMax=200M` successfully allocated and touched 600 MB by
  swapping). So swap genuinely *extends* the ceiling rather than just moving the pressure:
  the user slice now gets 54 GB RAM (`MemoryMax`) **plus** up to 32 GB of swap, while
  `MemoryHigh=46G` still stops a runaway from freezing the desktop.

- Trim the MCP roster. `pi` already has native `pg_query` / `web_fetch` / `web_search` tools, so
  `postgres-*`, `fetch` and `brave-search` MCP servers are redundant there. Consolidating
  `google-workspace` (defined twice: `claude-code/.mcp.json` *and* `~/.claude.json`) helps too.
  Measured usage across 266 session transcripts is in the "MCP roster" section below — the
  7 `postgres-*` servers are the standout: 252 invocations *total* across all history, yet
  they cost 7 processes per agent pane, and a herdr restore brings up 7 claude panes at once.
- Keep uptime sane. The build-up to 58 GB took a week; herdr now restores the whole workspace
  automatically (see `systemd/CLAUDE.md`), which removes the main reason to avoid rebooting.

**Not a cause** (do not chase these):
- `SLUB: Unable to allocate memory ... GFP_DMA` + `cs35l41-hda: Cannot Initialize Firmware.
  Error: -12` appear at **every** boot and on resume. The DMA zone is only 15 MB and the audio
  codec probe retries forever. Harmless boot noise.
- The NFS timeout to `granit.vedur.is` at 13:47 was the last thing logged before the silence, but
  the mounts are already hardened (`soft,timeo=50,retrans=2,nofail,_netdev,x-systemd.automount`)
  and nothing scans `/mnt_data` (syncthing syncs only `~/Sync` and `~/meeting-audio/inbox`). It was
  a symptom of the exhaustion, aggravated by the VPN collapsing. `x-systemd.idle-timeout=120` was
  added so a dead mount does not linger.
- `systemd-oomd` is enabled with `ManagedOOMMemoryPressure=kill` on `user@1000.service`, but it
  **never fired** in the frozen boot. It was almost certainly starved of CPU along with everything
  else, which is why the guards above rely on kernel-enforced cgroup limits rather than a userspace
  daemon.

## GPU / Nvidia Configuration

- **Modprobe**: `nvidia-drm.conf` enables DRM kernel mode setting (early KMS for Wayland)
- **dGPU sleep on battery** (2026-11-11): TLP sets `power/control=auto` on battery, but the RTX 2000 only reaches
  runtime D3 (`/sys/bus/pci/devices/0000:01:00.0/power/runtime_status` = `suspended`) when nothing uses it.
  `LIBVA_DRIVER_NAME=nvidia` (NVDEC, needs CUDA) made Chrome and Obsidian open `/dev/nvidia0` + `nvidia-uvm`
  and kept it awake; now `iHD` (`sway/.config/environment.d/vaapi.conf`, `intel-media-va-driver-non-free`).
  GPU jobs (`diesen-backfill` Whisper, `ConditionACPower=true`) also keep it awake. sway holding `card0` does not.
  Measured on battery: 72 W with Whisper on the dGPU, 21 W idle with the dGPU suspended.
- **Performance testing**: `nvidia.test` validation script
- **Wayland compatibility**: Early KMS required for optimal Sway performance

```bash
# Check GPU status
nvidia-smi
swaymsg -t get_outputs

# Test Nvidia configuration
./nvidia.test
```

## Wayland Compatibility

- **XWayland**: Legacy X11 application support enabled in Sway
- **Screen sharing**: Portal-based sharing for Wayland applications (xdg-desktop-portal-wlr)
- **Clipboard**: wl-clipboard for Wayland-native copy/paste
- **Environment**: PAM-based XDG configuration for consistent path resolution

## Input Device Management

- **Custom udev rules**: Advanced input device handling (`udevmon.yaml`)
- **Systemd service**: `udevmon.service` for persistent input customization
- **PAM environment**: Security and session management (`pam_env.conf`)

```bash
# Input device debugging
udevadm monitor --environment --udev

# Service management
sudo systemctl status udevmon
sudo systemctl restart udevmon
```

## MTP Device Automounting

Automatic mounting of MTP devices (Android-based devices like YoloBox) to `~/mnt/`.

### Components
- `~/.local/bin/mtp-automount` — Main automount script
- `~/.local/bin/mount-yolobox` / `umount-yolobox` — Convenience wrappers
- `/etc/udev/rules.d/99-mtp-automount.rules` — Udev rules for auto-detection
- `/usr/local/bin/mtp-automount-helper` — Udev helper script
- `~/.config/systemd/user/mtp-automount@.service` — Systemd template service

### Installation
```bash
sudo cp ~/.dotfiles/system/etc/udev/rules.d/99-mtp-automount.rules /etc/udev/rules.d/
sudo cp ~/.dotfiles/system/usr/local/bin/mtp-automount-helper /usr/local/bin/
sudo chmod +x /usr/local/bin/mtp-automount-helper
sudo udevadm control --reload-rules
```

### Usage
```bash
mtp-automount mount              # Mount first available MTP device
mtp-automount mount YoloBox      # Mount YoloBox specifically
mtp-automount unmount YoloBox    # Unmount YoloBox
mtp-automount list               # List known devices
```

**Adding new devices**: Edit `~/.local/bin/mtp-automount` and add entries to `MTP_DEVICES` array.

## Credentials Management

Secure credential storage using Ansible Vault encryption with GPG/pass integration:

```bash
# Initial setup
./scripts/setup_vault.sh

# Edit credentials
ansible-vault edit --vault-password-file ./scripts/ansible-vault-pass.sh credentials.vault

# Interactive credential management (recommended)
./scripts/add-credentials.sh
```

**Documentation**:
- `credentials.md` — Main setup and usage guide
- `emergency-recovery.md` — Lockout prevention and recovery
- `gpg-pass-tutorial.md` — GPG and Pass refresher
- `password-memory-strategy.md` — Backup and memory techniques

## Initial System Setup

Follow `install.txt` for complete installation including:
- System packages and dependencies
- Development environments (Node.js, Rust, Python, Go, R)
- Desktop environment components (Sway, Waybar, Rofi, Mako)
- Custom tools and utilities

```bash
# Deploy system configurations
sudo cp etc/fstab /etc/fstab
sudo cp usr/share/wayland-sessions/sway.desktop /usr/share/wayland-sessions/
sudo systemctl enable udevmon.service
```

## Configuration Gaps (Post-Reinstall TODO)

### Neomutt Email Setup
Structure present, needs configuration after laptop reinstallation:
- [ ] mbsync setup: `.mbsyncrc` created for Gmail
- [ ] Add Gmail app password: `pass insert email/bgovedur@gmail.com`
  - Get from: https://myaccount.google.com/apppasswords (create "Mail" app password)
- [ ] Run initial sync: `mbsync -a` (5-10 min first time)
- [ ] Add accounts: benedikt@klifursamband.is, afreksnefnd@klifursamband.is
- [ ] Set up notmuch for email indexing and search
- [ ] Reference: `~/notes/bgovault/2.Areas/Linux/NeoMutt_Email_System_Guide.md`

### Ranger File Manager
Minimal configuration (only rc.conf), needs proper setup.

### Google Drive MCP (KÍ)
OAuth credentials for `@modelcontextprotocol/server-gdrive`:
- [x] OAuth credentials backed up to `pass` (2026-02-18)
  - `pass show mcp/gdrive-oauth-keys` — Google Cloud client keys (project: KI-drive)
  - `pass show mcp/gdrive-credentials` — OAuth refresh token
  - Google account: KÍ Drive (benedikt@klifursamband.is), scope: `drive.readonly`
- **Restore after reinstall**:
  ```bash
  mkdir -p ~/.config/mcp-gdrive
  pass show mcp/gdrive-oauth-keys > ~/.config/mcp-gdrive/gcp-oauth.keys.json
  # Run the MCP server once to trigger OAuth flow for fresh refresh token
  ```

## Cross-References

- **General repository usage**: `../CLAUDE.md`
- **Ansible provisioning**: `../ansible/` (bootstrap, DATABASE_SETUP.md)
- **Systemd services**: `../systemd/CLAUDE.md`
- **MTP scripts**: `../local_bin/` (mtp-automount, mount-yolobox)

---

*Last reviewed: 2026-04-11*
