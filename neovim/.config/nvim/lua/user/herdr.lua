-- herdr bridge: send context from Neovim to any AI agent pane herdr tracks
-- (Claude Code, Pi, ...), no plugin needed — just the `herdr` CLI.
--
-- Two delivery modes:
--   paste  — `herdr pane send-text` wrapped in bracketed-paste escapes. The text
--            lands in the agent's prompt box and is NOT submitted; you review it
--            and press Enter in the agent pane. (Verified: the ESC[200~ … ESC[201~
--            sequence passes through send-text unchanged.)
--   submit — `herdr agent prompt`, which types the text and submits it.
--
-- Target choice: the last agent you picked is remembered for this Neovim session.
-- The picker lists agents in the current herdr workspace first, then agents whose
-- cwd matches Neovim's cwd, then the rest.
--
-- Keymaps live under <leader>ah (see M.setup()).

local M = {}

---@class HerdrAgent
---@field pane_id string
---@field agent string
---@field agent_status string
---@field cwd string
---@field workspace_id string
---@field terminal_title_stripped string

---@type HerdrAgent|nil
M.target = nil

local function notify(msg, level)
  vim.notify(msg, level or vim.log.levels.INFO, { title = "herdr" })
end

local function have_herdr()
  if vim.fn.executable("herdr") == 1 then
    return true
  end
  notify("`herdr` not found on PATH", vim.log.levels.ERROR)
  return false
end

---@return HerdrAgent[]
function M.list_agents()
  local res = vim.system({ "herdr", "agent", "list" }, { text = true }):wait(3000)
  if not res or res.code ~= 0 then
    notify("herdr agent list failed: " .. vim.trim((res and res.stderr) or "timeout"), vim.log.levels.ERROR)
    return {}
  end
  local ok, decoded = pcall(vim.json.decode, res.stdout)
  if not ok or type(decoded) ~= "table" then
    notify("could not parse herdr agent list output", vim.log.levels.ERROR)
    return {}
  end
  local agents = (decoded.result and decoded.result.agents) or {}

  local my_ws = vim.env.HERDR_WORKSPACE_ID
  local my_cwd = vim.fn.getcwd()
  local function rank(a)
    if my_ws and a.workspace_id == my_ws then
      return 0
    end
    if a.cwd == my_cwd then
      return 1
    end
    return 2
  end
  table.sort(agents, function(a, b)
    local ra, rb = rank(a), rank(b)
    if ra ~= rb then
      return ra < rb
    end
    return (a.pane_id or "") < (b.pane_id or "")
  end)
  return agents
end

local function label(a)
  local cwd = vim.fn.fnamemodify(a.cwd or "", ":~")
  local title = a.terminal_title_stripped or ""
  return string.format("%-6s %-8s %-8s %s  %s", a.agent or "?", a.agent_status or "?", a.pane_id or "?", cwd, title)
end

--- Pick a target agent; calls cb(agent) when chosen.
---@param cb? fun(agent: HerdrAgent)
function M.pick(cb)
  if not have_herdr() then
    return
  end
  local agents = M.list_agents()
  if #agents == 0 then
    notify("no herdr agents found", vim.log.levels.WARN)
    return
  end
  vim.ui.select(agents, { prompt = "herdr agent", format_item = label }, function(choice)
    if not choice then
      return
    end
    M.target = choice
    notify(("target: %s %s (%s)"):format(choice.agent, choice.pane_id, vim.fn.fnamemodify(choice.cwd, ":~")))
    if cb then
      cb(choice)
    end
  end)
end

--- Ensure a target exists (still alive), picking one if needed.
---@param cb fun(agent: HerdrAgent)
local function with_target(cb)
  if not have_herdr() then
    return
  end
  if M.target then
    for _, a in ipairs(M.list_agents()) do
      if a.pane_id == M.target.pane_id then
        M.target = a
        return cb(a)
      end
    end
    notify("previous target is gone, pick again", vim.log.levels.WARN)
    M.target = nil
  end
  M.pick(cb)
end

---@param text string
---@param submit boolean
function M.send(text, submit)
  if text == nil or text == "" then
    return
  end
  with_target(function(a)
    local cmd
    if submit then
      cmd = { "herdr", "agent", "prompt", a.pane_id, text }
    else
      cmd = { "herdr", "pane", "send-text", a.pane_id, "\27[200~" .. text .. "\27[201~" }
    end
    vim.system(cmd, { text = true }, function(res)
      vim.schedule(function()
        if res.code ~= 0 then
          notify("send failed: " .. vim.trim(res.stderr or ""), vim.log.levels.ERROR)
        else
          notify(("%s → %s %s"):format(submit and "submitted" or "pasted", a.agent, a.pane_id))
        end
      end)
    end)
  end)
end

-- ── Context builders ──────────────────────────────────────────────────────

--- Path relative to the target agent's cwd when possible, else ~-relative.
local function rel_path(buf)
  local abs = vim.api.nvim_buf_get_name(buf or 0)
  if abs == "" then
    return "[No Name]"
  end
  local base = (M.target and M.target.cwd) or vim.fn.getcwd()
  if abs:sub(1, #base + 1) == base .. "/" then
    return abs:sub(#base + 2)
  end
  return vim.fn.fnamemodify(abs, ":~")
end

--- `@path:line` (normal) or `@path:start-end` (range)
local function ref(l1, l2)
  local p = rel_path(0)
  if l2 and l2 ~= l1 then
    return ("@%s:%d-%d"):format(p, l1, l2)
  end
  return ("@%s:%d"):format(p, l1)
end

--- Visual selection → reference line + fenced code block.
local function selection_text()
  local s, e = vim.fn.getpos("v"), vim.fn.getpos(".")
  local l1, l2 = math.min(s[2], e[2]), math.max(s[2], e[2])
  local lines = vim.fn.getregion(s, e, { type = vim.fn.mode() })
  vim.api.nvim_feedkeys(vim.api.nvim_replace_termcodes("<Esc>", true, false, true), "n", false)
  local ft = vim.bo.filetype
  return ("%s\n```%s\n%s\n```\n"):format(ref(l1, l2), ft, table.concat(lines, "\n"))
end

--- Diagnostics for the buffer (or current line only) as a compact list.
local function diagnostics_text(line_only)
  local opts = line_only and { lnum = vim.fn.line(".") - 1 } or nil
  local diags = vim.diagnostic.get(0, opts)
  if #diags == 0 then
    return nil
  end
  local sev = { "ERROR", "WARN", "INFO", "HINT" }
  local out = { ("Diagnostics in %s:"):format(rel_path(0)) }
  for _, d in ipairs(diags) do
    table.insert(
      out,
      ("- %s:%d:%d %s [%s] %s"):format(
        rel_path(0),
        d.lnum + 1,
        d.col + 1,
        sev[d.severity] or "?",
        d.source or "",
        (d.message:gsub("\n", " "))
      )
    )
  end
  return table.concat(out, "\n") .. "\n"
end

-- ── Public actions ────────────────────────────────────────────────────────

function M.send_selection(submit)
  M.send(selection_text(), submit)
end

function M.send_ref(submit)
  M.send(ref(vim.fn.line(".")) .. " ", submit)
end

function M.send_file(submit)
  M.send("@" .. rel_path(0) .. " ", submit)
end

function M.send_diagnostics(line_only)
  local t = diagnostics_text(line_only)
  if not t then
    notify("no diagnostics " .. (line_only and "on this line" or "in buffer"))
    return
  end
  M.send(t, false)
end

--- Ask for a prompt; the current line ref (or selection) is prepended, then submitted.
function M.ask()
  local ctx
  if vim.fn.mode():match("[vV\22]") then
    ctx = selection_text()
  else
    ctx = ref(vim.fn.line("."))
  end
  vim.ui.input({ prompt = "herdr prompt: " }, function(input)
    if input and input ~= "" then
      M.send(ctx .. "\n" .. input, true)
    end
  end)
end

function M.focus()
  with_target(function(a)
    vim.system({ "herdr", "agent", "focus", a.pane_id })
  end)
end

function M.setup()
  local map = vim.keymap.set
  map("n", "<leader>aht", M.pick, { desc = "herdr: pick target agent" })
  map("n", "<leader>ahg", M.focus, { desc = "herdr: go to target agent" })
  map("n", "<leader>ahr", function() M.send_ref(false) end, { desc = "herdr: paste @file:line" })
  map("n", "<leader>ahf", function() M.send_file(false) end, { desc = "herdr: paste @file" })
  map("x", "<leader>ahs", function() M.send_selection(false) end, { desc = "herdr: paste selection" })
  map("x", "<leader>ahS", function() M.send_selection(true) end, { desc = "herdr: submit selection" })
  map("n", "<leader>ahd", function() M.send_diagnostics(false) end, { desc = "herdr: paste buffer diagnostics" })
  map("n", "<leader>ahD", function() M.send_diagnostics(true) end, { desc = "herdr: paste line diagnostics" })
  map({ "n", "x" }, "<leader>ahp", M.ask, { desc = "herdr: prompt with context (submit)" })
end

return M
