#!/usr/bin/env bash
#
# Power-Aware Lid Handler for Sway
#
# This script checks AC power status and performs different actions:
# - On AC power: Turn off screen only (keep system running)
# - On Battery: Full system suspend (save power)
# - On Battery + keep-awake flag: lock + screen off, suspend after 30 min if
#   the lid is still closed (transient user timer lid-delayed-suspend.timer,
#   cancelled on lid open). keep-awake is cleared on AC unplug by
#   ~/.local/bin/ac-unplug-watch, so this only applies when it was re-enabled
#   by hand while on battery.
#
# Usage:
#   lid-handler.sh close    # Called when lid closes
#   lid-handler.sh open     # Called when lid opens
#   lid-handler.sh delayed-suspend   # fired by lid-delayed-suspend.timer
#
# Sway bindings (--locked is required, see sway/config):
#   bindswitch --locked lid:on exec ~/.config/sway/scripts/lid-handler.sh close
#   bindswitch --locked lid:off exec ~/.config/sway/scripts/lid-handler.sh open

set -euo pipefail

# Configuration
LAPTOP_DISPLAY="eDP-1"
LOG_FILE="${XDG_RUNTIME_DIR:-/tmp}/sway-lid-handler.log"
KEEP_AWAKE="${XDG_RUNTIME_DIR:-/tmp}/keep-awake"
DELAY_UNIT="lid-delayed-suspend"
DELAY="30min"
WALLPAPER="${XDG_CONFIG_HOME:-$HOME/.config}/sway/wallpapers/mahdi-khomsaz-asset.jpg"

# Logging function
log() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] $*" >> "$LOG_FILE"
}

# Check if running on AC power
is_on_ac_power() {
    # Method 1: Try acpi command (most reliable)
    if command -v acpi &>/dev/null; then
        acpi -a 2>/dev/null | grep -q "on-line" && return 0
    fi

    # Method 2: Check sysfs (fallback)
    if [[ -f /sys/class/power_supply/AC/online ]]; then
        [[ "$(cat /sys/class/power_supply/AC/online)" == "1" ]] && return 0
    fi

    # Method 3: Check other AC adapters
    for adapter in /sys/class/power_supply/AC*/online; do
        if [[ -f "$adapter" ]] && [[ "$(cat "$adapter")" == "1" ]]; then
            return 0
        fi
    done

    # Default to battery (safer - will suspend)
    return 1
}

# Handle lid close
handle_lid_close() {
    if is_on_ac_power; then
        log "Lid closed on AC power - turning off display only"
        # Turn off display but keep system running
        swaymsg output "$LAPTOP_DISPLAY" power off
        # Optional: Save brightness setting
        brightnessctl -s &>/dev/null || true
    elif [[ -e "$KEEP_AWAKE" ]]; then
        log "Lid closed on battery with keep-awake - screen off, suspend in $DELAY if still closed"
        pgrep -x swaylock >/dev/null || swaylock -f -c 000000 -i "$WALLPAPER" &
        sleep 0.5
        swaymsg output "$LAPTOP_DISPLAY" power off
        systemctl --user stop "$DELAY_UNIT.timer" 2>/dev/null || true
        systemd-run --user --quiet --collect --unit="$DELAY_UNIT" --on-active="$DELAY" \
            "$0" delayed-suspend
    else
        log "Lid closed on battery - suspending system"
        # Lock screen first
        swaylock -f -c 000000 -i "$WALLPAPER" &
        # Brief delay to ensure lock screen appears
        sleep 0.5
        # Turn off display
        swaymsg output "$LAPTOP_DISPLAY" power off
        # Full system suspend
        "$HOME/.local/bin/sleep-guard" suspend-then-hibernate
    fi
}

# Handle lid open
handle_lid_open() {
    log "Lid opened - restoring display and brightness"
    systemctl --user stop "$DELAY_UNIT.timer" 2>/dev/null || true
    # Turn display back on
    swaymsg output "$LAPTOP_DISPLAY" power on
    # Restore brightness
    brightnessctl -r &>/dev/null || brightnessctl set 50% &>/dev/null || true
}

# Fired by the transient timer: suspend only if nothing changed meanwhile.
handle_delayed_suspend() {
    local lid=""
    for f in /proc/acpi/button/lid/*/state; do
        [[ -f "$f" ]] && lid=$(awk '{print $2}' "$f") && break
    done
    if [[ "$lid" != "closed" ]]; then
        log "Delayed suspend: lid is open - skipping"
    elif is_on_ac_power; then
        log "Delayed suspend: back on AC - skipping"
    else
        log "Delayed suspend: lid closed on battery for $DELAY - suspending"
        swaymsg 'output * power off'
        "$HOME/.local/bin/sleep-guard" suspend-then-hibernate
    fi
}

# Main logic
case "${1:-}" in
    close)
        handle_lid_close
        ;;
    open)
        handle_lid_open
        ;;
    delayed-suspend)
        handle_delayed_suspend
        ;;
    *)
        echo "Usage: $0 {close|open|delayed-suspend}"
        exit 1
        ;;
esac
