# holuhraun: setting it up from nothing

The always-on machine at home (Ubuntu 26.04 on a laptop, encrypted disk). Its settings are in `ansible/machines/`; here is
only what a person has to do. This repository is public: keep MAC and Tailscale addresses, the WiFi password and the state of
the machine out of it. Those are in the vault.

1. BIOS: Secure Boot on, start by itself when power returns (`OnByAcAttach`). Charger straight into the laptop, not a dock.
2. Install Ubuntu with disk encryption, install `openssh-server`, add your SSH key. `hostnamectl set-hostname holuhraun`.
3. Optional: `setup-sudo.sh` with a new `END`, temporary sudo without a password; a timer removes it. `off` ends it early.
   Install all updates and restart.
4. Put `MAC=`, `LAN=` and `TS=` for eldey in `/etc/wake-eldey.conf`.
5. Get the dotfiles and run `ansible/machines` (see its README). It stops and says what to do for:
   - the disk: `sudo bash setup-tpm.sh on`, with the disk password, then restart while sitting next to it
   - Tailscale: `sudo tailscale up`, and turn off key expiry on the admin page
   - SSH and firewall: `-e only=access`, then `sudo access-undo keep` from another terminal
6. WiFi is set up by hand: its settings contain the password.
