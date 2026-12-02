-- Dictation into the current buffer, reusing the `voice-input --toggle` script
-- (faster-whisper, auto-detects Icelandic/English, same as Super+Shift+v).
-- 1st <M-v>: start recording. 2nd <M-v>: stop → transcribe → insert at the
-- position where recording started. voice-input always copies the text to the
-- clipboard, so we read it back from `wl-paste`.

local M = {}
local pending = nil ---@type {buf: integer, row: integer, col: integer, insert: boolean}|nil

local function notify(msg, level)
  vim.notify(msg, level or vim.log.levels.INFO, { title = "dictate" })
end

function M.toggle()
  if vim.fn.executable("voice-input") ~= 1 then
    return notify("voice-input not on PATH", vim.log.levels.ERROR)
  end
  if not pending then
    local pos = vim.api.nvim_win_get_cursor(0)
    pending = { buf = vim.api.nvim_get_current_buf(), row = pos[1], col = pos[2], insert = vim.fn.mode() == "i" }
    vim.system({ "voice-input", "--toggle" })
    notify("recording… <M-v> to stop")
    return
  end
  local p = pending
  pending = nil
  notify("transcribing…")
  vim.system({ "voice-input", "--toggle" }, {}, function(res)
    if res.code ~= 0 then
      return vim.schedule(function()
        notify("voice-input failed (no audio?)", vim.log.levels.WARN)
      end)
    end
    local clip = vim.system({ "wl-paste", "--no-newline" }, { text = true }):wait()
    vim.schedule(function()
      local text = vim.trim(clip.stdout or "")
      if text == "" or not vim.api.nvim_buf_is_valid(p.buf) then
        return notify("nothing transcribed", vim.log.levels.WARN)
      end
      local line = vim.api.nvim_buf_get_lines(p.buf, p.row - 1, p.row, false)[1] or ""
      -- In insert mode the cursor sits *before* col; in normal mode insert after the char.
      local col = p.insert and p.col or math.min(p.col + 1, #line)
      local sep = (col > 0 and line:sub(col, col):match("%S")) and " " or ""
      vim.api.nvim_buf_set_text(p.buf, p.row - 1, col, p.row - 1, col, { sep .. text })
      notify(("inserted %d chars"):format(#text))
    end)
  end)
end

function M.setup()
  vim.keymap.set({ "n", "i" }, "<M-v>", M.toggle, { desc = "Dictate (voice-input, is/en)" })
end

return M
