#!/bin/bash
# kanshi-hotplug.sh — ask kanshi to re-match its profiles whenever the SET of
# connected screens changes (run by kanshi-hotplug.service).
#
# Why: DisplayLink dock outputs trickle in over seconds. On 2026-12-02 kanshi
# saw 4 of 5 screens, applied the catch-all `other`, and never re-matched when
# DP-2 arrived — the desk stayed in a wrong layout until a manual re-apply.
# A reload (SIGHUP) re-matches from the top of the config.
#
# Loop safety: sway sends an `output` event for EVERY change, including the
# ones kanshi itself makes while applying a profile (and wdisplays arranging).
# So we fingerprint only the connected set — name + make/model/serial of ALL
# outputs, active or not (work-dup disables one) — never positions/modes, and
# reload only when that fingerprint changes. Events are debounced until the
# screens have been quiet for $SETTLE seconds.
set -uo pipefail

SETTLE=3

fingerprint() {
    swaymsg -t get_outputs -r 2>/dev/null |
        jq -c '[.[] | "\(.name)|\(.make)|\(.model)|\(.serial)"] | sort'
}

last=$(fingerprint)   # kanshi handles the state at login itself
logger -t kanshi-hotplug "watching; screens: $last"

swaymsg -m -t subscribe '["output"]' |
    while read -r _; do
        # Debounce: swallow further events until $SETTLE s of silence.
        while read -r -t "$SETTLE" _; do :; done
        now=$(fingerprint)
        [[ -n $now && $now != "$last" ]] || continue
        logger -t kanshi-hotplug "screens changed → reload kanshi: $now"
        last=$now
        systemctl --user reload kanshi.service
    done
