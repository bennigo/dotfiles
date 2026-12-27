# holuhraun: home server setup

Files and scripts for the always-on machine at home (Ubuntu 26.04 on a laptop, encrypted disk). Copies of what is
installed there. Machine name, staying awake and the battery limit have moved to Ansible: `ansible/machines/`. The rest is
**not stowed and not run by Ansible yet.** This repository is public: keep MAC and Tailscale
addresses, the WiFi password and the state of the machine out of this folder. Those are in the vault.

| File | What it does |
|---|---|
| `setup-sudo.sh` | temporary sudo without a password; a timer removes it at `END`. `off` ends it early |
| `setup-net.sh` | cable address, SSH keys only, firewall. `apply` undoes itself after 20 minutes unless confirmed with `keep` |
| `setup-tpm.sh` | the TPM chip unlocks the disk at startup, the disk password still works. `on`, `off`, `check` |
| `files/` | the installed settings, same paths as on the machine |

## Set up again

1. Install Ubuntu with disk encryption, turn on Secure Boot, install `openssh-server`, add your SSH key.
2. Set a new `END` in `setup-sudo.sh` and run it. Install all updates and restart.
3. Name: `hostnamectl set-hostname holuhraun`, then run `ansible/machines` (see its README). It does the rest of the name,
   no sleep, and the battery limit.
4. `setup-net.sh apply`, log in again from another terminal, then `setup-net.sh keep`.
5. Install `tpm2-tools`, run `setup-tpm.sh on`, restart while sitting next to it.
6. Install Tailscale, then `ufw allow in on tailscale0 to any port 22 proto tcp`. Log in with `tailscale up` and
   turn off key expiry on the admin page.
7. `wake-eldey`: install `etherwake`, copy it to `/usr/local/libexec/etherwake-net-raw` (root:bgo, mode 0750) and run
   `setcap cap_net_raw+ep` on the copy. Put `MAC=`, `LAN=` and `TS=` for eldey in `/etc/wake-eldey.conf`.
8. Turn off `bluetooth`, `ModemManager`, `openvpn`, `cups`, `cups.socket`, `cups.path` and `cups-browsed`.

An undo timer must use a fixed clock time (`--on-calendar`). `--on-active` timers start again when systemd reloads,
and `netplan apply` reloads it.
