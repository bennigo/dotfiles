-- Markdown tables that re-align as you type. <Tab>/<S-Tab> jump between cells
-- (only inside a table; elsewhere Tab behaves as before). <A-t> inserts a new
-- table, <A-h>/<A-l> add a column, <A-d> deletes one, <A-S-hjkl> move
-- rows/columns. Insert-row maps are off: their <A-j>/<A-k> would shadow
-- LazyVim's move-line in markdown; just use o/O and the row is formatted.
return {
  "SCJangra/table-nvim",
  ft = { "markdown" },
  opts = {
    mappings = {
      insert_row_up = false,
      insert_row_down = false,
    },
  },
}
