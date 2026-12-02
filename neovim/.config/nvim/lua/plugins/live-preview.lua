-- live-preview.nvim replaces markdown-preview.nvim (unmaintained since 2024):
-- pure Lua, KaTeX + Mermaid, scroll sync. LazyVim's markdown extra maps
-- <leader>cp to markdown-preview; we take that key over.
return {
  { "iamcco/markdown-preview.nvim", enabled = false },
  {
    "brianhuster/live-preview.nvim",
    cmd = "LivePreview",
    keys = {
      { "<leader>cp", "<cmd>LivePreview start<cr>", ft = "markdown", desc = "Markdown browser preview" },
    },
    opts = {},
  },
}
