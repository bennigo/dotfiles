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
| `power` | stay awake with the lid closed, limit the battery charge |
| `notify` | alerts to the phone with `ntfy`, through Tailscale only. Any job can send: `curl -d "text" localhost:2586/$(hostname)` |
| `jobs` | the user's timers. `job_owner` in `group_vars/all.yml` says which machine runs each one; it is off everywhere else |

- A module is `true` (set up), `false` (turn off and remove its settings) or not listed (leave alone).
- **A second run must report `changed=0`.**
- New module: `roles/<name>/`, its name in `module_order` in `site.yml`, a row here.
- This repository is public: no addresses, no secrets.
