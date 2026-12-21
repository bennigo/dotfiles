#!/data/data/com.termux/files/usr/bin/bash
# Home-screen toggle: record; stop/transcribe/copy. Never submits a pi prompt.
set -euo pipefail
umask 077
HOST="bgo@100.85.139.92"
STATE="$HOME/.local/state/say-eldey"
mkdir -p "$STATE"
AUDIO="$STATE/prompt.m4a"
RECORDING="$STATE/recording"
PENDING="$STATE/pending"

message() {
    printf '%s\n' "$*"
    termux-toast "$*" >/dev/null 2>&1 || true
}
fail() {
    message "$*"
    printf 'Press Enter to close.\n'
    read -r _ || true
    exit 1
}

# Ignore duplicate taps while uploading/transcribing.
exec 9>"$STATE/lock"
flock -n 9 || { message 'Already processing — please wait.'; exit 0; }

if [[ -f "$RECORDING" ]]; then
    message 'Stopping recording…'
    termux-microphone-record -q || fail 'Could not stop recording. Try again.'
    sleep 1
    mv "$RECORDING" "$PENDING"
elif [[ ! -f "$PENDING" ]]; then
    # Do not hijack a recording started by another app/script.
    if termux-microphone-record -i | grep -Eq '"isRecording"[[:space:]]*:[[:space:]]*true'; then
        fail 'Another recording is active. Stop it first.'
    fi
    rm -f "$AUDIO"
    termux-microphone-record -f "$AUDIO" -l 120 || fail 'Could not start recording.'
    if ! termux-microphone-record -i | grep -Eq '"isRecording"[[:space:]]*:[[:space:]]*true'; then
        fail 'Recording did not start. Check microphone permission.'
    fi
    touch "$RECORDING"
    message 'Recording Icelandic. Tap the shortcut again to stop (maximum 2 minutes).'
    exit 0
fi

[[ -s "$AUDIO" ]] || fail 'Recording is empty. Check microphone permission.'
message 'Transcribing on eldey — keep this screen open…'
# No remote filename/cleanup or non-interactive PATH assumptions: audio uses stdin.
# Preserve audio on failure; the next tap retries instead of overwriting it.
if ! ssh -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=15 \
    -o ServerAliveCountMax=3 "$HOST" '~/.local/bin/phone-transcribe' \
    < "$AUDIO" > "$STATE/transcript.new"; then
    fail 'Transcription failed. Check Tailscale/eldey, then tap again to retry.'
fi
[[ -s "$STATE/transcript.new" ]] || fail 'No speech detected. Audio kept for retry.'
mv "$STATE/transcript.new" "$STATE/last-transcript.txt"

# Android clipboard restrictions: run as a foreground widget, not a background task.
if ! termux-clipboard-set < "$STATE/last-transcript.txt"; then
    printf '\n'; cat "$STATE/last-transcript.txt"; printf '\n'
    fail 'Clipboard failed. Text saved in ~/.local/state/say-eldey/last-transcript.txt'
fi
rm -f "$PENDING" "$AUDIO"
message 'Copied! Switch to Termius and paste into pi.'
printf '\n'; cat "$STATE/last-transcript.txt"; printf '\n'
printf '\nPress Enter to close.\n'
read -r _ || true
