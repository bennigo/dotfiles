#!/bin/sh
# Alternate LLM backends for Claude Code (the Anthropic-format CLI).
#
# Claude Code speaks the Anthropic wire protocol. Both Moonshot (Kimi) and
# DeepSeek publish Anthropic-compatible endpoints, so we just redirect the base
# URL + auth token + per-tier model IDs and launch `claude` as usual.
#
# Notes:
#   - One backend is bound per PROCESS (env-at-launch), so these are wrappers,
#     not in-session switches. Quit and relaunch to change provider.
#   - Each wrapper reads its one key from `pass` at launch; never inline a key
#     here — sessions get exported/shared.
#   - Claude Code selects models by TIER (opus/sonnet/haiku) + subagent model,
#     not a single ANTHROPIC_MODEL. We pin every tier so no request silently
#     falls back to Anthropic's servers.
#
# Verified against provider docs + live auth test 2026-08-02:
#   - Kimi has TWO separate billing systems with different keys/endpoints:
#       * Subscription (Moderato/Allegretto/...): api.kimi.com/coding, key from
#         kimi.com/code/console, models k3.1-pro / kimi-for-coding. THIS IS THE PAID PLAN.
#       * Pay-as-you-go API: api.moonshot.ai/anthropic, key KIMI_API_KEY,
#         model kimi-k3 — metered, currently no balance (429). See cc-kimi-api.
#   - Providers rename models often; if a model 404s, re-check
#     kimi.com/code/docs and api-docs.deepseek.com.

# First line of a pass entry, or nothing (locked store, missing entry).
_pass_key() { pass show "$1" 2>/dev/null | head -1; }

# --- Kimi Code SUBSCRIPTION (Moderato) — default ------------------------
# Key: KIMI_CODE_API_KEY, created at https://www.kimi.com/code/console.
# Model: k3.1-pro (256k ctx on Moderato). Its own default effort is max, which eats quota,
# so effort is set to high. Override with CC_KIMI_MODEL / CLAUDE_CODE_EFFORT_LEVEL.
cc-kimi() {
  local key="${KIMI_CODE_API_KEY:-$(_pass_key tokens/kimi_code_api_key)}"
  if [ -z "$key" ]; then
    echo "cc-kimi: no key in pass (tokens/kimi_code_api_key)." >&2
    echo "         Create a subscription key at https://www.kimi.com/code/console" >&2
    return 1
  fi
  local model="${CC_KIMI_MODEL:-k3.1-pro}"
  ANTHROPIC_BASE_URL="https://api.kimi.com/coding" \
  ANTHROPIC_AUTH_TOKEN="$key" \
  ANTHROPIC_MODEL="$model" \
  ANTHROPIC_DEFAULT_FABLE_MODEL="$model" \
  ANTHROPIC_DEFAULT_OPUS_MODEL="$model" \
  ANTHROPIC_DEFAULT_SONNET_MODEL="$model" \
  ANTHROPIC_DEFAULT_HAIKU_MODEL="$model" \
  CLAUDE_CODE_SUBAGENT_MODEL="$model" \
  CLAUDE_CODE_EFFORT_LEVEL="${CLAUDE_CODE_EFFORT_LEVEL:-high}" \
  CLAUDE_CODE_AUTO_COMPACT_WINDOW=262144 \
  CLAUDE_CODE_MAX_CONTEXT_TOKENS=262144 \
    claude "$@"
}

# --- Kimi pay-as-you-go API (metered) — fallback ------------------------
# Uses tokens/kimi_api_key on the global platform. Only useful with PAYG balance.
cc-kimi-api() {
  local key="${KIMI_API_KEY:-$(_pass_key tokens/kimi_api_key)}"
  if [ -z "$key" ]; then
    echo "cc-kimi-api: no key in pass (tokens/kimi_api_key)" >&2
    return 1
  fi
  local model="${CC_KIMI_MODEL:-kimi-k3}"
  ANTHROPIC_BASE_URL="https://api.moonshot.ai/anthropic" \
  ANTHROPIC_AUTH_TOKEN="$key" \
  ANTHROPIC_MODEL="$model" \
  ANTHROPIC_DEFAULT_OPUS_MODEL="$model" \
  ANTHROPIC_DEFAULT_SONNET_MODEL="$model" \
  ANTHROPIC_DEFAULT_HAIKU_MODEL="$model" \
  CLAUDE_CODE_SUBAGENT_MODEL="$model" \
    claude "$@"
}

# --- DeepSeek -----------------------------------------------------------
# Two tiers: deepseek-v4-pro (opus/sonnet) | deepseek-v4-flash (haiku/subagents).
# Override with CC_DEEPSEEK_PRO_MODEL / CC_DEEPSEEK_FLASH_MODEL.
cc-deepseek() {
  local key="${DEEPSEEK_API_KEY:-$(_pass_key tokens/deepseek_api_key)}"
  if [ -z "$key" ]; then
    echo "cc-deepseek: no key in pass (tokens/deepseek_api_key)" >&2
    return 1
  fi
  local pro="${CC_DEEPSEEK_PRO_MODEL:-deepseek-v4-pro}"
  local flash="${CC_DEEPSEEK_FLASH_MODEL:-deepseek-v4-flash}"
  ANTHROPIC_BASE_URL="https://api.deepseek.com/anthropic" \
  ANTHROPIC_AUTH_TOKEN="$key" \
  ANTHROPIC_MODEL="$pro" \
  ANTHROPIC_DEFAULT_OPUS_MODEL="$pro" \
  ANTHROPIC_DEFAULT_SONNET_MODEL="$pro" \
  ANTHROPIC_DEFAULT_HAIKU_MODEL="$flash" \
  CLAUDE_CODE_SUBAGENT_MODEL="$flash" \
  CLAUDE_CODE_EFFORT_LEVEL="${CLAUDE_CODE_EFFORT_LEVEL:-max}" \
    claude "$@"
}

# Short forms, matching the cc/cca/ccf family in aliases-claude.zsh
alias cck='cc-kimi'
alias ccd='cc-deepseek'

# pi with session auto-approve — answers permission asks (incl. the nohup-wrapper
# floor that stalled the Whisper queue for hours); deny rules still apply.
# Flag goes LAST so it never swallows a prompt argument (per pi-permission-system docs).
# Subcommands (update/list/config/auth/mcp/install/...) don't take --auto-approve,
# so they run bare. -ne/--no-extensions launches too: the extension that owns
# the flag isn't loaded there.
pi() {
  case "${1:-}" in
    install|remove|uninstall|update|list|config|auth|mcp|--help|-h|--version|-V)
      command pi "$@" ;;
    *)
      # -ne / --no-extensions: permission extension isn't loaded, so the flag is unknown
      case " $* " in
        *" -ne "*|*" --no-extensions "*) command pi "$@" ;;
        *) command pi "$@" --auto-approve ;;
      esac ;;
  esac
}

# Local-model Pi, lean context (~1.4K tokens instead of ~26K) on an Ollama model.
# `pil [model] [pi options]` — see `pi-local --help`. A script, so the pi() wrapper
# and its --auto-approve do not apply.
alias pil='pi-local'
