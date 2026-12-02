-- Markdown → PDF / DOCX / print from Neovim, via the `print-md` script
-- (pandoc + ~/.local/share/pandoc/defaults/md-*.yaml: lang=is, Obsidian
-- wikilinks/callouts). Everything runs async with vim.system — no blocking `:!`.
--
-- Live preview: <leader>mv builds the PDF into ~/.cache/md-preview/ and opens
-- zathura once; while preview is on for a buffer, every :w rebuilds it and
-- zathura reloads the file on its own.

local M = {}

local function notify(msg, level)
  vim.notify(msg, level or vim.log.levels.INFO, { title = "md-export" })
end

---@param args string[] extra print-md flags
---@param on_ok? fun(out: string)
function M.run(args, on_ok)
  local file = vim.api.nvim_buf_get_name(0)
  if file == "" or vim.bo.filetype ~= "markdown" then
    notify("not a markdown file", vim.log.levels.WARN)
    return
  end
  if vim.bo.modified then
    vim.cmd("silent write")
  end
  local cmd = vim.list_extend({ "print-md" }, args)
  table.insert(cmd, file)
  vim.system(cmd, { text = true }, function(res)
    vim.schedule(function()
      if res.code ~= 0 then
        local err = vim.trim(res.stderr or "")
        -- pandoc/LaTeX errors can be long; show the tail.
        local lines = vim.split(err, "\n")
        notify("failed:\n" .. table.concat(vim.list_slice(lines, math.max(1, #lines - 8)), "\n"), vim.log.levels.ERROR)
        return
      end
      local out = vim.trim(res.stdout or "")
      if on_ok then
        on_ok(out)
      end
    end)
  end)
end

local group = vim.api.nvim_create_augroup("md_export_preview", { clear = true })

function M.preview_toggle()
  local buf = vim.api.nvim_get_current_buf()
  if vim.b[buf].md_preview then
    vim.b[buf].md_preview = false
    vim.api.nvim_clear_autocmds({ group = group, buffer = buf })
    notify("live PDF preview off")
    return
  end
  vim.b[buf].md_preview = true
  vim.api.nvim_create_autocmd("BufWritePost", {
    group = group,
    buffer = buf,
    callback = function()
      M.run({ "--view" })
    end,
  })
  M.run({ "--view" }, function()
    notify("live PDF preview on — :w rebuilds")
  end)
end

function M.export(kind)
  M.run({ "--" .. kind }, function(out)
    notify("wrote " .. vim.fn.fnamemodify(out, ":~"))
  end)
end

function M.print(extra)
  local args = vim.split(extra or "", "%s+", { trimempty = true })
  M.run(args, function()
    notify("sent to printer: " .. vim.fn.expand("%:t"))
  end)
end

function M.setup()
  vim.api.nvim_create_user_command("MdExport", function(a)
    local kind = a.args ~= "" and a.args or "pdf"
    if kind == "view" then
      M.preview_toggle()
    else
      M.export(kind)
    end
  end, {
    nargs = "?",
    complete = function()
      return { "pdf", "docx", "view" }
    end,
    desc = "Export markdown (pdf|docx|view)",
  })

  vim.api.nvim_create_user_command("PrintMd", function(a)
    M.print(a.args)
  end, { nargs = "?", desc = "Print markdown via pandoc (options: --duplex --draft --gray)" })

  vim.api.nvim_create_autocmd("FileType", {
    group = vim.api.nvim_create_augroup("md_export_keys", { clear = true }),
    pattern = "markdown",
    callback = function(ev)
      local function map(lhs, fn, desc)
        vim.keymap.set("n", lhs, fn, { buffer = ev.buf, desc = desc })
      end
      map("<leader>mv", M.preview_toggle, "Markdown: live PDF preview (toggle)")
      map("<leader>me", function() M.export("pdf") end, "Markdown: export PDF")
      map("<leader>mx", function() M.export("docx") end, "Markdown: export DOCX")
    end,
  })
end

return M
