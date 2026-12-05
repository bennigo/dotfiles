-- A herdr pane next to Neovim that runs an agent (Claude Code, Pi, …).
-- Shared by user/claude_herdr.lua and user/pi.lua ("herdr mode").
--
-- Each pane is *paired* with the Neovim pane that opened it, so herdr can jump
-- between the two: inside the agent pane the toggle key goes to the agent, not
-- Neovim, so herdr itself binds it (config.toml: alt+c → claude, alt+p → pi) to
-- `herdr-pair-toggle <name> <key>`, which jumps within a pair and forwards the
-- key unchanged to every other pane.
--
-- Pairs: $XDG_RUNTIME_DIR/herdr-pair/<name>/<pane id, ':'→'_'> = partner pane id

local M = {}

local function run(cmd)
  local res = vim.system(cmd, { text = true }):wait(5000)
  return res and res.code == 0, res
end
M.run = run

--- Is this Neovim running inside a herdr pane?
function M.in_herdr()
  return vim.env.HERDR_PANE_ID ~= nil and vim.fn.executable("herdr") == 1
end

---@class HerdrPane
---@field name string
---@field pane_id string|nil
local Pane = {}
Pane.__index = Pane

---@param name string  pair namespace, e.g. "claude" or "pi"
---@return HerdrPane
function M.new(name)
  return setmetatable({ name = name, pane_id = nil }, Pane)
end

function Pane:_pair_file(pane)
  local dir = (vim.env.XDG_RUNTIME_DIR or "/tmp") .. "/herdr-pair/" .. self.name
  return dir .. "/" .. (pane:gsub(":", "_")), dir
end

function Pane:_write_pair()
  local nvim_pane = vim.env.HERDR_PANE_ID
  local f1, dir = self:_pair_file(nvim_pane)
  vim.fn.mkdir(dir, "p")
  vim.fn.writefile({ self.pane_id }, f1)
  vim.fn.writefile({ nvim_pane }, (self:_pair_file(self.pane_id)))
end

function Pane:_drop_pair()
  if self.pane_id then
    os.remove((self:_pair_file(self.pane_id)))
  end
  if vim.env.HERDR_PANE_ID then
    os.remove((self:_pair_file(vim.env.HERDR_PANE_ID)))
  end
end

--- Is the pane still open?
function Pane:alive()
  if not self.pane_id then
    return false
  end
  if run({ "herdr", "pane", "get", self.pane_id }) then
    return true
  end
  self:_drop_pair()
  self.pane_id = nil
  return false
end

function Pane:focus()
  -- `herdr agent focus` only knows agent panes; the socket's pane.focus takes any id.
  if vim.fn.executable("herdr-pair-toggle") == 1 and run({ "herdr-pair-toggle", "focus", self.pane_id }) then
    return
  end
  run({ "herdr", "agent", "focus", self.pane_id })
end

--- Open the pane (split right of Neovim) running `cmd_string`, or focus it if open.
---@param cmd_string string  typed into the pane's shell (a shell stays when it exits)
---@param env table<string,string>|nil
---@param focus boolean|nil  default true
---@return boolean ok
function Pane:open(cmd_string, env, focus)
  focus = focus ~= false
  if self:alive() then
    if focus then
      self:focus()
    end
    return true
  end
  local cmd = {
    "herdr", "pane", "split",
    "--pane", vim.env.HERDR_PANE_ID,
    "--direction", "right",
    "--ratio", "0.5",
    "--cwd", vim.fn.getcwd(),
    focus and "--focus" or "--no-focus",
  }
  for k, v in pairs(env or {}) do
    vim.list_extend(cmd, { "--env", ("%s=%s"):format(k, tostring(v)) })
  end
  local ok, res = run(cmd)
  if not ok then
    vim.notify(("herdr pane split failed: %s"):format(vim.trim(res and res.stderr or "")), vim.log.levels.ERROR,
      { title = self.name .. "/herdr" })
    return false
  end
  self.pane_id = vim.json.decode(res.stdout).result.pane.pane_id
  self:_write_pair()
  run({ "herdr", "pane", "run", self.pane_id, cmd_string })
  return true
end

function Pane:close()
  if self:alive() then
    run({ "herdr", "pane", "close", self.pane_id })
  end
  self:_drop_pair()
  self.pane_id = nil
end

--- Paste text into the agent's prompt (bracketed paste) or submit it, then focus the pane.
---@param submit boolean|nil
---@return boolean ok
function Pane:send(text, submit)
  if not self:alive() then
    return false
  end
  local cmd = submit and { "herdr", "agent", "prompt", self.pane_id, text }
    or { "herdr", "pane", "send-text", self.pane_id, "\27[200~" .. text .. "\27[201~" }
  local ok = run(cmd)
  if ok then
    self:focus()
  end
  return ok
end

--- Read an on/off flag: vim.g[gvar] if set, else env var == "1" (cached into vim.g).
function M.flag(gvar, envvar)
  if vim.g[gvar] == nil then
    vim.g[gvar] = vim.env[envvar] == "1"
  end
  return vim.g[gvar] == true
end

--- `:<Cmd> on|off|toggle` for a flag.
function M.flag_command(cmd_name, gvar, envvar, label)
  vim.api.nvim_create_user_command(cmd_name, function(o)
    if o.args == "on" then
      vim.g[gvar] = true
    elseif o.args == "off" then
      vim.g[gvar] = false
    else
      vim.g[gvar] = not M.flag(gvar, envvar)
    end
    vim.notify(("%s in a herdr pane: %s%s"):format(
      label,
      vim.g[gvar] and "on" or "off",
      (vim.g[gvar] and not M.in_herdr()) and " (but Neovim is not inside herdr → float)" or ""
    ), vim.log.levels.INFO, { title = label .. "/herdr" })
  end, { nargs = "?", complete = function() return { "on", "off", "toggle" } end })
end

return M
