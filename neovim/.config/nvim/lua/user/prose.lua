-- Prose tools for Icelandic writing:
--   * GreynirCorrect grammar/spelling check → vim.diagnostic (script: greynir-lint)
--   * read aloud with piper (script: read-aloud, Icelandic voices ugla/bui)
--
-- Greynir is slow-ish (≈1–2 s per page, full parse), so it never runs while
-- typing: run it on demand, or switch on "check on save" per buffer.
-- Both scripts live in local_bin; see local_bin/CLAUDE.md.

local M = {}

local ns = vim.api.nvim_create_namespace("greynir")
local running = {} ---@type table<integer, vim.SystemObj>
local on_save = {} ---@type table<integer, boolean>

local function notify(msg, level)
  vim.notify(msg, level or vim.log.levels.INFO, { title = "prose" })
end

-- ── GreynirCorrect ────────────────────────────────────────────────────────

---@param buf? integer
---@param quiet? boolean  don't report "no issues"
function M.check(buf, quiet)
  buf = (buf == nil or buf == 0) and vim.api.nvim_get_current_buf() or buf
  if vim.fn.executable("greynir-lint") ~= 1 then
    notify("greynir-lint not found (uv tool install reynir-correct)", vim.log.levels.ERROR)
    return
  end
  if running[buf] then
    running[buf]:kill(15)
  end
  local text = table.concat(vim.api.nvim_buf_get_lines(buf, 0, -1, false), "\n") .. "\n"
  local tick = vim.api.nvim_buf_get_changedtick(buf)
  running[buf] = vim.system({ "greynir-lint" }, { stdin = text, text = true }, function(res)
    vim.schedule(function()
      running[buf] = nil
      if not vim.api.nvim_buf_is_valid(buf) or res.signal ~= 0 then
        return
      end
      if res.code ~= 0 then
        notify("greynir-lint failed: " .. vim.trim(res.stderr or ""), vim.log.levels.ERROR)
        return
      end
      if vim.api.nvim_buf_get_changedtick(buf) ~= tick then
        return -- buffer changed meanwhile; positions would be stale
      end
      local diags = {}
      for line in (res.stdout or ""):gmatch("[^\n]+") do
        local ok, d = pcall(vim.json.decode, line)
        if ok and type(d) == "table" then
          local suggest = d.suggest ~= vim.NIL and d.suggest or nil
          table.insert(diags, {
            lnum = d.lnum,
            col = d.col,
            end_lnum = d.end_lnum,
            end_col = d.end_col,
            -- spelling (S…/W…) as hints, grammar/phrasing as warnings
            severity = d.code:match("^[SW]") and vim.diagnostic.severity.HINT or vim.diagnostic.severity.WARN,
            source = "greynir",
            code = d.code,
            message = d.message,
            user_data = { suggest = suggest },
          })
        end
      end
      vim.diagnostic.set(ns, buf, diags)
      if not quiet or #diags > 0 then
        notify(#diags == 0 and "Greynir: engar athugasemdir" or ("Greynir: %d athugasemdir"):format(#diags))
      end
    end)
  end)
end

function M.clear(buf)
  vim.diagnostic.reset(ns, buf or 0)
end

--- The Greynir diagnostic under the cursor, if any.
---@return vim.Diagnostic?
local function diag_at_cursor()
  local lnum, col = unpack(vim.api.nvim_win_get_cursor(0))
  lnum = lnum - 1
  for _, d in ipairs(vim.diagnostic.get(0, { namespace = ns })) do
    if (lnum > d.lnum or (lnum == d.lnum and col >= d.col))
      and (lnum < d.end_lnum or (lnum == d.end_lnum and col < d.end_col))
    then
      return d
    end
  end
end

---@param d vim.Diagnostic
local function apply_diag(d)
  vim.api.nvim_buf_set_text(0, d.lnum, d.col, d.end_lnum, d.end_col, { d.user_data.suggest })
  -- the replaced range is fixed: drop just this diagnostic, keep the rest.
  -- get() returns fresh copies (positions already moved by the edit), so
  -- match on line + code + message instead of identity.
  local rest = vim.tbl_filter(function(x)
    return not (x.lnum == d.lnum and x.code == d.code and x.message == d.message)
  end, vim.diagnostic.get(0, { namespace = ns }))
  vim.diagnostic.set(ns, 0, rest)
end

--- Replace the Greynir diagnostic under the cursor with its suggestion.
function M.apply()
  local d = diag_at_cursor()
  if not d then
    notify("engin Greynir-athugasemd hér", vim.log.levels.WARN)
  elseif not (d.user_data and d.user_data.suggest and d.user_data.suggest ~= "") then
    notify("engin tillaga: " .. d.message, vim.log.levels.WARN)
  else
    apply_diag(d)
  end
end

--- z= with Greynir: on a Greynir diagnostic that has a suggestion, offer it
--- first, followed by Vim's spelling suggestions for the word under the
--- cursor; anywhere else this is plain z= (counts like 2z= keep working).
function M.spell_suggest()
  local d = diag_at_cursor()
  local g = d and d.user_data and d.user_data.suggest
  if not g or g == "" then
    vim.api.nvim_feedkeys((vim.v.count > 0 and vim.v.count or "") .. "z=", "n", false)
    return
  end
  local word = vim.fn.expand("<cword>")
  local items = { { label = ("Greynir: %s  (%s)"):format(g, d.message), greynir = true } }
  for _, s in ipairs(word ~= "" and vim.fn.spellsuggest(word, 15) or {}) do
    table.insert(items, { label = s, word = s })
  end
  vim.ui.select(items, {
    prompt = ("Leiðrétting fyrir „%s“"):format(word),
    format_item = function(i)
      return i.label
    end,
  }, function(choice)
    if not choice then
      return
    end
    if choice.greynir then
      apply_diag(d)
    else
      -- replace only the word under the cursor, like z= does
      vim.cmd("normal! \"_ciw" .. choice.word)
    end
  end)
end

--- Toggle "check on save" for the current buffer.
function M.toggle_on_save()
  local buf = vim.api.nvim_get_current_buf()
  on_save[buf] = not on_save[buf]
  local group = vim.api.nvim_create_augroup("greynir_on_save_" .. buf, { clear = true })
  if on_save[buf] then
    vim.api.nvim_create_autocmd("BufWritePost", {
      group = group,
      buffer = buf,
      callback = function()
        M.check(buf, true)
      end,
    })
    -- edits invalidate positions: drop old marks as soon as text changes
    vim.api.nvim_create_autocmd({ "TextChanged", "InsertEnter" }, {
      group = group,
      buffer = buf,
      callback = function()
        M.clear(buf)
      end,
    })
    M.check(buf)
    notify("Greynir við vistun: á")
  else
    M.clear(buf)
    notify("Greynir við vistun: af")
  end
end

-- ── Read aloud (piper) ────────────────────────────────────────────────────

---@param text string
---@param markdown boolean
function M.read(text, markdown)
  if vim.fn.executable("read-aloud") ~= 1 then
    notify("read-aloud not found", vim.log.levels.ERROR)
    return
  end
  local cmd = { "read-aloud" }
  if markdown then
    table.insert(cmd, "--markdown")
  end
  vim.system(cmd, { stdin = text, text = true }, function(res)
    if res.code ~= 0 then
      vim.schedule(function()
        notify("read-aloud: " .. vim.trim(res.stderr or ""), vim.log.levels.ERROR)
      end)
    end
  end)
end

function M.read_selection()
  local lines = vim.fn.getregion(vim.fn.getpos("v"), vim.fn.getpos("."), { type = vim.fn.mode() })
  vim.api.nvim_feedkeys(vim.api.nvim_replace_termcodes("<Esc>", true, false, true), "n", false)
  M.read(table.concat(lines, "\n"), vim.bo.filetype == "markdown")
end

--- Normal mode: read from the cursor line to the end of the buffer.
function M.read_from_cursor()
  local lines = vim.api.nvim_buf_get_lines(0, vim.fn.line(".") - 1, -1, false)
  M.read(table.concat(lines, "\n"), vim.bo.filetype == "markdown")
end

function M.stop()
  vim.system({ "read-aloud", "--stop" })
end

function M.setup()
  vim.api.nvim_create_user_command("Greynir", function(o)
    if o.args == "clear" then
      M.clear()
    elseif o.args == "toggle" then
      M.toggle_on_save()
    else
      M.check()
    end
  end, { nargs = "?", complete = function() return { "clear", "toggle" } end, desc = "GreynirCorrect check" })

  vim.api.nvim_create_autocmd("FileType", {
    pattern = { "markdown", "text", "gitcommit" },
    group = vim.api.nvim_create_augroup("user_prose_keys", { clear = true }),
    callback = function(ev)
      local function map(mode, lhs, rhs, desc)
        vim.keymap.set(mode, lhs, rhs, { buffer = ev.buf, desc = desc })
      end
      map("n", "<leader>mg", M.check, "Greynir: check buffer")
      map("n", "<leader>mG", M.toggle_on_save, "Greynir: toggle check on save")
      map("n", "<leader>ma", M.apply, "Greynir: apply suggestion")
      map("n", "<leader>mc", M.clear, "Greynir: clear")
      map("n", "z=", M.spell_suggest, "Spelling suggestions (+ Greynir)")
      map("n", "<leader>mr", M.read_from_cursor, "Read aloud from cursor (toggle)")
      map("x", "<leader>mr", M.read_selection, "Read selection aloud")
      map("n", "<leader>ms", M.stop, "Stop reading aloud")
    end,
  })
end

return M
