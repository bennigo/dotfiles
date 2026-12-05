-- Optional: run Claude Code in a herdr pane next to Neovim instead of the
-- Snacks float. A custom claudecode.nvim terminal provider.
--
-- claudecode.nvim still runs its WebSocket/MCP server inside Neovim; the pane
-- just gets the env it needs (CLAUDE_CODE_SSE_PORT, ENABLE_IDE_INTEGRATION),
-- so selections, @-mentions, diffs and diagnostics work exactly as with the
-- float. Differences: the pane is a real herdr agent (sidebar status,
-- notifications, `herdr agent …`, the <leader>ah bridge), it survives closing
-- Neovim, and <M-c> jumps between the two panes rather than toggling a float
-- (herdr binds alt+c → herdr-claude-toggle; see below).
--
-- Off by default. Enable with any of:
--   NVIM_CLAUDE_HERDR=1 nvim …        (env, at startup)
--   vim.g.claude_herdr = true         (e.g. in options.lua)
--   :ClaudeHerdr on | off | toggle    (at runtime — the provider is chosen per call)
-- Outside herdr (no $HERDR_PANE_ID) it is never used: claudecode falls back to Snacks.

local M = {}

---@type string|nil
M.pane_id = nil

local function notify(msg, level)
  vim.notify(msg, level or vim.log.levels.INFO, { title = "claude/herdr" })
end

function M.enabled()
  if vim.g.claude_herdr == nil then
    vim.g.claude_herdr = vim.env.NVIM_CLAUDE_HERDR == "1"
  end
  return vim.g.claude_herdr == true
end

local function in_herdr()
  return vim.env.HERDR_PANE_ID ~= nil and vim.fn.executable("herdr") == 1
end

local function run(cmd)
  local res = vim.system(cmd, { text = true }):wait(5000)
  return res and res.code == 0, res
end

-- <M-c> back and forth: inside the Claude pane the key goes to Claude Code, so
-- herdr itself binds alt+c to `herdr-claude-toggle`, which jumps between the two
-- panes of a pair written here and forwards the key everywhere else.
local PAIR_DIR = (vim.env.XDG_RUNTIME_DIR or "/tmp") .. "/claude-herdr"

local function pair_file(pane)
  return PAIR_DIR .. "/" .. (pane:gsub(":", "_"))
end

local function write_pair(nvim_pane, claude_pane)
  vim.fn.mkdir(PAIR_DIR, "p")
  vim.fn.writefile({ claude_pane }, pair_file(nvim_pane))
  vim.fn.writefile({ nvim_pane }, pair_file(claude_pane))
end

local function drop_pair(claude_pane)
  if claude_pane then
    os.remove(pair_file(claude_pane))
  end
  if vim.env.HERDR_PANE_ID then
    os.remove(pair_file(vim.env.HERDR_PANE_ID))
  end
end

-- (defined after the pair helpers: a `local function` is only visible below it)
--- Is our Claude pane still open?
function M.alive()
  if not M.pane_id then
    return false
  end
  if run({ "herdr", "pane", "get", M.pane_id }) then
    return true
  end
  drop_pair(M.pane_id)
  M.pane_id = nil
  return false
end

--- True when Claude Code currently lives in a herdr pane (used by the prompt helpers).
function M.active()
  return M.enabled() and in_herdr() and M.alive()
end

local function focus_pane()
  -- `herdr agent focus` only knows agent panes; the socket's pane.focus takes any pane id.
  if vim.fn.executable("herdr-claude-toggle") == 1 and run({ "herdr-claude-toggle", "focus", M.pane_id }) then
    return
  end
  run({ "herdr", "agent", "focus", M.pane_id })
end

-- ── claudecode.nvim terminal provider interface ───────────────────────────
-- claudecode falls back to its *native* terminal (not Snacks) when a custom
-- provider reports unavailable, so this provider is always "available" and
-- delegates every call to the Snacks provider while herdr mode is off.

local H = {} -- herdr implementation

---@param cmd_string string
---@param env_table table<string,string>
---@param focus boolean|nil
function H.open(cmd_string, env_table, _, focus)
  focus = focus ~= false
  if M.alive() then
    if focus then
      focus_pane()
    end
    return
  end
  local cmd = {
    "herdr", "pane", "split",
    "--pane", vim.env.HERDR_PANE_ID,
    "--direction", "right",
    "--ratio", "0.5",
    "--cwd", vim.fn.getcwd(),
    focus and "--focus" or "--no-focus",
  }
  for k, v in pairs(env_table or {}) do
    vim.list_extend(cmd, { "--env", ("%s=%s"):format(k, tostring(v)) })
  end
  local ok, res = run(cmd)
  if not ok then
    notify("herdr pane split failed: " .. vim.trim(res and res.stderr or ""), vim.log.levels.ERROR)
    return
  end
  M.pane_id = vim.json.decode(res.stdout).result.pane.pane_id
  write_pair(vim.env.HERDR_PANE_ID, M.pane_id)
  -- Typed into the pane's shell, so when Claude exits you keep a shell there.
  run({ "herdr", "pane", "run", M.pane_id, cmd_string })
end

function H.close()
  if M.alive() then
    run({ "herdr", "pane", "close", M.pane_id })
  end
  drop_pair(M.pane_id)
  M.pane_id = nil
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
  return M.enabled() and in_herdr()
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
  if not M.alive() then
    return false
  end
  local ok = run({ "herdr", "pane", "send-text", M.pane_id, "\27[200~" .. text .. "\27[201~" })
  if ok then
    focus_pane()
  end
  return ok
end

function M.setup()
  vim.api.nvim_create_user_command("ClaudeHerdr", function(o)
    local arg = o.args
    if arg == "on" then
      vim.g.claude_herdr = true
    elseif arg == "off" then
      vim.g.claude_herdr = false
    else
      vim.g.claude_herdr = not M.enabled()
    end
    notify(("Claude Code in a herdr pane: %s%s"):format(
      vim.g.claude_herdr and "on" or "off",
      (vim.g.claude_herdr and not in_herdr()) and " (but Neovim is not inside herdr → float)" or ""
    ))
  end, { nargs = "?", complete = function() return { "on", "off", "toggle" } end })
end

return M
