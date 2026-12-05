-- Optional: run Claude Code in a herdr pane next to Neovim instead of the
-- Snacks float. A custom claudecode.nvim terminal provider.
--
-- claudecode.nvim still runs its WebSocket/MCP server inside Neovim; the pane
-- just gets the env it needs (CLAUDE_CODE_SSE_PORT, ENABLE_IDE_INTEGRATION),
-- so selections, @-mentions, diffs and diagnostics work exactly as with the
-- float. Differences: the pane is a real herdr agent (sidebar status,
-- notifications, `herdr agent …`, the <leader>ah bridge), it survives closing
-- Neovim, and <M-c> jumps between the two panes rather than toggling a float
-- (herdr binds alt+c → `herdr-pair-toggle claude alt+c`; see user/herdr_pane.lua).
--
-- Off by default. Enable with any of:
--   NVIM_CLAUDE_HERDR=1 nvim …        (env, at startup)
--   vim.g.claude_herdr = true         (e.g. in options.lua)
--   :ClaudeHerdr on | off | toggle    (at runtime — the provider is chosen per call)
-- Outside herdr (no $HERDR_PANE_ID) it is never used: claudecode falls back to Snacks.

local hp = require("user.herdr_pane")

local M = {}

local pane = hp.new("claude")

function M.enabled()
  return hp.flag("claude_herdr", "NVIM_CLAUDE_HERDR")
end

function M.alive()
  return pane:alive()
end

--- True when Claude Code currently lives in a herdr pane (used by the prompt helpers).
function M.active()
  return M.enabled() and hp.in_herdr() and pane:alive()
end

-- ── claudecode.nvim terminal provider interface ───────────────────────────
-- claudecode falls back to its *native* terminal (not Snacks) when a custom
-- provider reports unavailable, so this provider is always "available" and
-- delegates every call to the Snacks provider while herdr mode is off.

local H = {} -- herdr implementation

function H.open(cmd_string, env_table, _, focus)
  pane:open(cmd_string, env_table, focus)
end

function H.close()
  pane:close()
end

-- A pane can't be hidden like a float: every toggle means open-or-focus.
function H.simple_toggle(cmd_string, env_table, cfg)
  H.open(cmd_string, env_table, cfg, true)
end
H.focus_toggle = H.simple_toggle
H.toggle = H.simple_toggle
function H.ensure_visible() end
function H.get_active_bufnr()
  return nil
end

local function use_herdr()
  return M.enabled() and hp.in_herdr()
end

local function snacks()
  return require("claudecode.terminal.snacks")
end

local P = {}

function P.setup(cfg)
  snacks().setup(cfg)
end

for _, name in ipairs({ "open", "close", "simple_toggle", "focus_toggle", "toggle", "ensure_visible", "get_active_bufnr" }) do
  P[name] = function(...)
    local impl = use_herdr() and H or snacks()
    if impl[name] then
      return impl[name](...)
    end
  end
end

function P.is_available()
  return true
end

function P._get_terminal_for_test()
  return nil
end

M.provider = P

--- Paste text into the Claude pane's prompt (bracketed paste, not submitted).
function M.paste(text)
  return pane:send(text, false)
end

function M.setup()
  hp.flag_command("ClaudeHerdr", "claude_herdr", "NVIM_CLAUDE_HERDR", "Claude Code")
end

return M
