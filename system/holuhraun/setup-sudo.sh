#!/bin/bash
# Temporary passwordless sudo for bgo on this machine. Removes itself at END.
#   start:   sudo bash setup-sudo.sh
#   end now: sudo bash setup-sudo.sh off
set -euo pipefail
END="2027-01-01 00:00:00"
RULE=/etc/sudoers.d/90-setup-nopasswd
UNIT=/etc/systemd/system/setup-nopasswd-off

[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
case "$(hostname)" in agent|holuhraun) ;; *) echo "only for agent/holuhraun"; exit 1 ;; esac

if [ "${1:-on}" = off ]; then
  rm -f "$RULE"
  systemctl disable --now setup-nopasswd-off.timer 2>/dev/null || true
  rm -f "$UNIT.timer" "$UNIT.service"
  systemctl daemon-reload
  echo "Passwordless sudo is OFF."
  exit 0
fi

[ "$(date +%s)" -lt "$(date -d "$END" +%s)" ] || { echo "end time $END has passed"; exit 1; }

# 1. The switch-off first, so the rule never exists without it.
cat > "$UNIT.service" <<EOF
[Unit]
Description=Remove the temporary passwordless sudo rule
[Service]
Type=oneshot
ExecStart=/usr/bin/rm -f $RULE
EOF
# Persistent: also runs after a restart or sleep, if the time passed meanwhile.
cat > "$UNIT.timer" <<EOF
[Unit]
Description=Remove the temporary passwordless sudo rule at $END
[Timer]
OnCalendar=$END
Persistent=true
[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable setup-nopasswd-off.timer
# restart, not start: a timer that has already fired once stays active and would not be wound up again.
systemctl restart setup-nopasswd-off.timer
[ -n "$(systemctl show -P NextElapseUSecRealtime setup-nopasswd-off.timer)" ] ||
  { echo "the switch-off is not scheduled: rule NOT added"; exit 1; }

# 2. The rule, checked before it is put in place.
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'bgo ALL=(ALL:ALL) NOPASSWD: ALL' > "$tmp"
visudo -cf "$tmp"
install -o root -g root -m 0440 "$tmp" "$RULE"

echo "Passwordless sudo is ON for bgo until $END."
systemctl list-timers setup-nopasswd-off.timer --no-pager
