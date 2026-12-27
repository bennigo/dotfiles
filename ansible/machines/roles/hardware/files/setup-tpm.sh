#!/bin/bash
# Let the TPM chip unlock the disk at startup. The disk password keeps working.
#   sudo bash setup-tpm.sh on | off | check
set -euo pipefail
DISK=/dev/nvme0n1p3
NAME=dm_crypt-0
CONF=/etc/dracut.conf.d/60-tpm2.conf
B=/root/setup-backup-tpm
K=$(uname -r)
INITRD=/boot/initrd.img-$K
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
[ "$(hostname)" = holuhraun ] || { echo "only for holuhraun"; exit 1; }

tpm_opens() { cryptsetup open --test-passphrase --token-only --token-type systemd-tpm2 "$DISK" </dev/null; }

build() {  # build next to the real file, check it, then swap it in
  local new=$INITRD.new list
  rm -f "$new"
  dracut --force --quiet "$new" "$K"
  list=$(lsinitrd "$new")
  for w in "$@" systemd-cryptsetup etc/crypttab dm-crypt.ko; do
    grep -q -- "$w" <<<"$list" || { echo "startup file lacks $w"; rm -f "$new"; return 1; }
  done
  chmod 600 "$new"
  mv "$new" "$INITRD"
}

case "${1:-}" in
on)
  mokutil --sb-state | grep -q enabled || { echo "Secure Boot is off, stopping"; exit 1; }
  grep -q "^$NAME " /etc/crypttab || { echo "unexpected /etc/crypttab, stopping"; exit 1; }
  mkdir -p -m 700 "$B"
  [ -e "$B/crypttab" ] || cp -a /etc/crypttab "$INITRD" "$B/"

  echo "Type the DISK password when asked."
  systemd-cryptenroll --wipe-slot=tpm2 --tpm2-device=auto --tpm2-pcrs=7 "$DISK"
  tpm_opens || { echo "The TPM could not open the disk. Startup files not changed."; exit 1; }
  echo "The TPM can open the disk."

  echo 'add_dracutmodules+=" tpm2-tss "' > "$CONF"
  grep -q "^$NAME .*tpm2-device=auto" /etc/crypttab || sed -i "/^$NAME /s/\$/,tpm2-device=auto/" /etc/crypttab
  if ! build libtss2-tcti-device libtss2-esys libcryptsetup-token-systemd-tpm2; then
    cp -a "$B/crypttab" /etc/crypttab; rm -f "$CONF"
    echo "FAILED: startup files put back, the disk password works as before."; exit 1
  fi
  echo "READY: restart to test. If the TPM fails, it asks for the disk password as before."
  ;;
off)
  systemd-cryptenroll --wipe-slot=tpm2 "$DISK"
  [ ! -e "$B/crypttab" ] || cp -a "$B/crypttab" /etc/crypttab
  rm -f "$CONF"
  build
  echo "OFF: only the disk password opens the disk."
  ;;
check)
  systemd-cryptenroll "$DISK"
  sed -E 's/UUID=[^ ]*/UUID=…/' /etc/crypttab
  if tpm_opens; then echo "TPM opens the disk: yes"; else echo "TPM opens the disk: no"; fi
  ;;
*) echo "use: on | off | check"; exit 1 ;;
esac
