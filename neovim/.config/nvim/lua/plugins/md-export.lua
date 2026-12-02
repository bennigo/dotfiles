-- Markdown → PDF/DOCX/print (async) + live PDF preview in zathura.
-- Module: lua/user/md_export.lua; script: print-md; pandoc defaults: stow pkg `pandoc`.

local ok, md = pcall(require, "user.md_export")
if ok then
  md.setup()
end

return {}
