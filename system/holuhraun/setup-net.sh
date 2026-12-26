#!/bin/bash
# Cable address, SSH with keys only, firewall. Undoes itself after 20 minutes
# unless the user confirms with "keep".
#   sudo bash setup-net.sh apply [minutes] | keep | undo
set -euo pipefail
WIRED=/etc/netplan/60-wired.yaml
SSHD=/etc/ssh/sshd_config.d/10-keys-only.conf
SELF=/usr/local/sbin/setup-net.sh
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
[ "$(hostname)" = holuhraun ] || { echo "only for holuhraun"; exit 1; }

case "${1:-}" in
keep)
  systemctl is-active --quiet undo-net.timer || { echo "Nothing to confirm: no undo is waiting."; exit 1; }
  systemctl stop undo-net.timer
  echo "KEPT: cable address, SSH keys only and firewall stay on."
  ;;
undo)
  ufw --force disable || true
  rm -f "$SSHD" "$WIRED"
  systemctl reload ssh || true
  netplan apply
  echo "UNDONE: firewall off, SSH passwords on, cable setting removed."
  ;;
apply)
  [ -s /home/bgo/.ssh/authorized_keys ] || { echo "no SSH key installed, stopping"; exit 1; }
  if [ "$0" != "$SELF" ]; then install -o root -g root -m 0700 "$0" "$SELF"; fi
  systemctl stop undo-net.timer 2>/dev/null || true
  # A fixed clock time: "--on-active" timers move when systemd reloads, which netplan does.
  min="${2:-20}"
  systemd-run --quiet --unit=undo-net --on-calendar="$(date -d "+$min min" '+%F %T')" \
    --timer-property=AccuracySec=1s "$SELF" undo

  printf 'network:\n  version: 2\n  ethernets:\n    enp0s31f6:\n      dhcp4: true\n' > "$WIRED"
  chmod 600 "$WIRED"
  netplan generate

  printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin no\n' > "$SSHD"
  sshd -t
  systemctl reload ssh

  ufw default deny incoming
  ufw default allow outgoing
  ufw allow from 192.168.50.0/24 to any port 22 proto tcp comment 'SSH from home'
  ufw allow from fe80::/10 to any port 22 proto tcp comment 'SSH from home (IPv6 link)'
  ufw --force enable

  systemd-run --quiet --collect --on-active=2s netplan apply
  systemctl list-timers undo-net.timer --no-pager | sed -n 2p
  ;;
*) echo "use: apply | keep | undo"; exit 1 ;;
esac
