# Machines built from modules

The new setup. Each machine lists its modules in `inventory/host_vars/<name>.yml` and runs Ansible **on itself**.
It will replace `../bootstrap.yml`, one module at a time. eldey still uses the old playbook and has no modules here.

```bash
sudo apt install ansible-core git
git clone https://github.com/bennigo/dotfiles ~/.dotfiles
cd ~/.dotfiles/ansible/machines
ansible-playbook site.yml --limit "$(hostname)" --check --diff   # dry run
ansible-playbook site.yml --limit "$(hostname)"                  # for real; add -K if sudo asks for a password
ansible-playbook site.yml --limit "$(hostname)" -e only=power    # one module, or several with commas
```

It stops if the chosen machine is not this one, if a module name is unknown, or (for real) if files here are not committed.

| Module | What it does |
|---|---|
| `core` | basic programs, machine name, jobs run without anyone logged in. Cannot be turned off |
| `updates` | installs Ubuntu's ordinary fixes, Chrome, Tailscale and Flatpak programs every night, besides the security updates that Ubuntu installs anyway. Never restarts the machine. The job `update-watch` tells the phone about failures and a needed restart. Not covered: Pi (`pi update`), `openconnect` 9.21. Tests: `tests/test_update_watch.py` |
| `hardware` | checks that the TPM chip opens the disk (`roles/hardware/files/setup-tpm.sh` turns it on), turns off services not needed |
| `power` | stay awake with the lid closed, limit the battery charge |
| `notify` | alerts to the phone with `ntfy`, through Tailscale only. Any job can send: `curl -d "text" localhost:2586/$(hostname)` |
| `access` | SSH with keys only, firewall, cable address, Tailscale. See below |
| `homenet` | `wake-eldey`, and `router-watch` with alerts to the phone. By hand: its settings, its own SSH key, and on the router the script that key may run (`router-watch router-script`) |
| `shell` | zsh with the user's setup as login shell, command line tools, `herdr` always running. Links single files, never folders, so programs do not write into this repository |
| `toolchains` | Python (uv), Node, Go, Rust, R, C compiler. From Ubuntu where possible |
| `editor` | Neovim, with plugins in the versions from `lazy-lock.json`, language servers and parsers. Needs `shell` and `toolchains` |
| `desktop` | Sway, Waybar, kitty and the rest, chosen at the login screen. Screens: `roles/desktop/files/kanshi-<machine>` |
| `apps` | Chrome, Obsidian, LibreOffice, Zotero, GIMP, Inkscape, Spotify, Termius, Zoom, Syncthing (not started), map tools (QGIS, GMT, QMapShack, Viking), LaTeX, Typst, Mermaid |
| `postgres` | PostgreSQL 18, only from the machine itself |
| `secrets` | the programs for the password stores, `pass` (open) and `passl` (locked). Never the keys or passwords |
| `mail` | neomutt, mbsync, notmuch, msmtp, and the settings for three accounts. This machine only fetches: nothing is sent back or deleted on the server. The job `mail-fetch` runs every 10 minutes and never asks for a passphrase |
| `work` | the work VPN (`vpn-vedur`), what `mount-ananas` needs, and the work network drives. The VPN never starts by itself |
| `science` | Miniforge in `~/.miniforge`, pygmt, and the environment `gpslibrary` with the GPS packages straight from their repositories |
| `ai_cli` | Claude Code and Pi with the shared rules and skills. By hand: `/login` in each, and unlocking `claude-private`. Settings are copied once, memory and conversations stay on each machine |
| `backup` | installs `restic`. eldey saves itself to `~/backup/eldey` on holuhraun twice a day with `backup-home` (`local_bin`, timers in `systemd/`), encrypted before it is sent. Tests: `tests/test_backup_home.py` |
| `jobs` | the user's timers. `job_owner` in `group_vars/all.yml` says which machine runs each one; it is off everywhere else. `store-sync` syncs the password stores and the dotfiles every 15 minutes. With `jobs_dotfiles_pull_only: true` the machine only fetches the dotfiles. Tests: `tests/test_store_sync.py` `vault-sync` commits, merges and pushes the notes every 15 minutes (eldey runs it too, with its own settings in `systemd/`); a conflict changes nothing and is reported to the phone at once. `daily-watch-server` (10:00) tells the phone when a backup in `~/backup` is old, a job of this machine has not worked, a git server cannot be reached or the disk is almost full. Tests: `tests/test_daily_watch.py` |

**`access` can lock you out**, so a normal run only compares and stops if something differs, also if a firewall rule is there
that is not described. To change it: `-e only=access`, then log in from another terminal and run `sudo access-undo keep`
within 15 minutes. Otherwise the earlier settings come back by themselves, also after a restart.

- A module is `true` (set up), `false` (turn off and remove its settings) or not listed (leave alone).
- **A second run must report `changed=0`.**
- New module: `roles/<name>/`, its name in `module_order` in `site.yml`, a row here.
- This repository is public: no addresses, no secrets.

## Work drives

The list has work names in it, so it is not here but in `/etc/work-vpn/drives` on each machine (ordinary fstab lines, all under
`/mnt_data`). To copy it from a machine that has the drives, then run the module `work`:

```bash
grep -E '^[^#].*[[:space:]]/mnt_data/' /etc/fstab | ssh OTHER 'sudo tee /etc/work-vpn/drives >/dev/null'
```

A drive connects when something opens it while the VPN is on, and lets go after 10 idle minutes or when the VPN goes off.
