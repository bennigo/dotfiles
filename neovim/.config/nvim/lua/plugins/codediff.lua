-- codediff.nvim — VSCode-style review of working-tree changes (char-level diff,
-- stage/unstage/discard per hunk). Useful for reviewing what an agent changed.
return {
  "esmuellert/codediff.nvim",
  dependencies = { "MunifTanjim/nui.nvim" },
  cmd = "CodeDiff",
  keys = {
    { "<leader>gR", "<cmd>CodeDiff<cr>", desc = "Review changes (codediff)" },
  },
  opts = {},
}
