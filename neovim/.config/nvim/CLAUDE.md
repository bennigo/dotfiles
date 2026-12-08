# Neovim Configuration - LazyVim-based IDE

This file provides context for Claude Code when working with this Neovim configuration.

## Overview

**Editor**: Neovim nightly, built from source (RelWithDebInfo) — see Installation & Build
**Foundation**: LazyVim with extensive customization
**Multi-language**: Python, R, LaTeX, Lua, Markdown, C/C++
**Key Integrations**: Claude Code, PostgreSQL Database UI, Obsidian, R Statistical Computing

This is a production IDE for scientific computing (GPS/GNSS data processing), knowledge management (Obsidian), and multi-language development.

## Critical Integrations

### Claude Code (AI Pair Programming - Primary)

**File**: `lua/plugins/claude-code.lua`
**Primary Keymap**: `<M-c>` (toggle/focus)
**Leader Mappings**: `<leader>aci` (toggle), `<leader>acc` (focus), `<leader>acs` (send),
  `<leader>acd/D` (accept/reject diff), `<leader>acp` (compose prompt),
  `<leader>ace` (expand stub), `<leader>acR` (remote control)

**Configuration**:
- Floating window: 95% width, 95% height
- Diff: vertical split, keeps terminal focus
- Auto-close diffs on accept
- WebSocket connection to Claude Code CLI
- Transparency enabled (winblend: 30)
- Remote control: `<leader>acR` opens Claude Code with `--remote-control` flag, accessible from phone/browser via claude.ai/code or QR code scan
- Fallback focus: `<C-M-c>` returns focus to Claude Code (for when a diff steals focus)
- Hide from inside the terminal: `<M-c>`
- Prompt compose: `<leader>acp` opens a scratch buffer; `<C-s>` inside it sends the buffer to the Claude
  Code terminal via bracketed paste **with no trailing newline** — it pastes into the prompt and you
  press Enter there. It also clears the scratch, closes it, and copies the text to the `+` register as
  a fallback when no Claude terminal is found. Contrast with Pi's `<C-s>`, which appends a newline and
  submits.
- Scratch persistence: the compose buffer is a real file at
  `~/.local/share/nvim/scratch/<hash>.markdown` (+ a `.meta` name index), auto-written whenever it is
  hidden and keyed by **name + filetype + cwd** (branch/count disabled in this config). So `q` only
  closes the float — nothing is lost. Re-run `<leader>acp` to toggle it back with its content, or use
  `<leader>S` (`Snacks.scratch.select()`) to pick any saved prompt scratch, including one belonging to
  another project directory. `<leader>.` is LazyVim's generic "Scratch" buffer — a different file.

- **Optional herdr-pane mode** (`lua/user/claude_herdr.lua`): `:ClaudeHerdr on|off|toggle`, or start
  with `NVIM_CLAUDE_HERDR=1` / `vim.g.claude_herdr = true`. A custom claudecode terminal provider splits
  a herdr pane to the right (with the IDE env `CLAUDE_CODE_SSE_PORT`, `ENABLE_IDE_INTEGRATION`) and types
  the claude command there; the MCP/WebSocket bridge (selections, diffs, diagnostics) is unchanged.
  `<M-c>` jumps between Neovim and the pane in **both** directions (a pane can't be hidden). That needs
  herdr: in the Claude pane the key goes to Claude Code, so herdr binds a direct `alt+c` to
  `herdr-pair-toggle claude alt+c`, which jumps between the panes Neovim pairs in
  `$XDG_RUNTIME_DIR/herdr-pair/claude/` (written on open, removed on close) and forwards `alt+c` unchanged
  to every other pane (so the Snacks float toggle still works). Pane handling is shared with Pi in
  `lua/user/herdr_pane.lua`. `<leader>acp`/`ace` paste into the pane. While off,
  or outside herdr, every call is delegated to the Snacks provider — needed because claudecode falls back
  to the *native* terminal, not Snacks, when a custom provider reports unavailable.

**Removed (2026-12-02)**: Avante (upstream now needs a heavy Rust build, rustc ≥1.97; CodeCompanion kept instead), Copilot (subscription ended), Codeium

### CodeCompanion (Secondary AI - Local Ollama)

**File**: `lua/plugins/codecompanion.lua`
**Status**: Kept (2026-12-02) over Avante
**Leader Mappings**: `<leader>C*`

**Philosophy**: "Like Zed AI" - chat + quick inline edits with deep Neovim integration
- Pure Lua, no native build step
- Deep LSP/buffer integration via variables (`#buffer`, `#lsp`)
- Slash commands for context injection (`/buffer`, `/file`, `/help`)

**Key Commands**:
- `<leader>Cc`: Toggle chat window
- `<leader>Ci`: Inline edit (quick changes in buffer)
- `<leader>Cp`: Action palette (all available actions)
- `<leader>Ce/f/t`: Explain/Fix/Test code (visual mode)
- `<leader>CA`: Claude Code as an **ACP agent** in a CodeCompanion chat (`claude-agent-acp`, npm
  `@agentclientprotocol/claude-agent-acp`; uses the existing `claude` login — if a token is ever
  needed, `claude setup-token` → `pass`, and `env = { CLAUDE_CODE_OAUTH_TOKEN = "cmd:pass show …" }`)
- `<leader>CK`: Kimi as an ACP agent (`kimi acp`)
- Adapters use the upstream `adapters.http` / `adapters.acp` layout

### Pi Coding Agent (Minimal Terminal AI)

**File**: `lua/user/pi.lua` (module) + `lua/plugins/pi.lua` (loader + LSP key-conflict fix)
**Primary Keymap**: `<M-p>` (toggle), `<C-M-p>` (secondary toggle — for keyboard layouts where
  right-Alt/AltGr never reaches Neovim as `<M-p>`)
**Leader Mappings**: `<leader>ait` (toggle), `<leader>aif` (focus), `<leader>ais` (send selection,
  visual), `<leader>aip` (compose prompt), `<leader>aik` (kill), `<leader>aiR` (restart)

**Configuration**:
- Floating terminal window: 95% width, 95% height, float title `π Pi`
- Border: rounded, winblend: 30 (transparency)
- Default: uses pi's settings.json defaults (currently deepseek-v4-pro). To switch provider, edit `pi/.config/pi/agent/settings.json` or use `/model` inside pi TUI.
- Terminal hide: `<M-p>` from inside terminal mode (Snacks' buffer-local `t`-mode keymap)
- Prompt compose: `<leader>aip` opens scratch buffer, `<C-s>` sends to Pi **and submits**
  (appends a newline — unlike Claude Code's `<C-s>`)
- Scratch persistence: same mechanics as Claude Code's compose buffer — `q` only closes the float
  (the text is auto-written to `~/.local/share/nvim/scratch/`), re-run `<leader>aip` to toggle it back
  with content intact, or `<leader>S` to pick any saved prompt scratch. See the Claude Code section.
- Binary resolution: `vim.fn.exepath("pi")` with fallbacks to `~/.local/share/npm-global/bin/pi`;
  the spawned terminal gets a patched `PATH` (npm-global/bin + node's directory). Needed because
  `pi`'s shebang is `#!/usr/bin/env node` and the Sway/systemd user PATH does **not** contain
  npm-global, so a launcher-started Neovim would otherwise flash-and-die

**⚠️ Gotchas (each cost a debugging session on 2026-09-23)**:

1. **`Snacks.terminal` has no `name` option** — verified against snacks.nvim git history, it never
   existed. A Snacks terminal buffer is named `term://<cwd>//<pid>:<cmd>`, so finding it by a friendly
   name silently matches nothing, and every feature built on that lookup (send selection, kill,
   focus) fails with no error. Identity must come from the Snacks terminal object returned by
   `Snacks.terminal()` or from `vim.b[buf].snacks_terminal` (`{ cmd, id, cwd, env }`). Claude Code's
   equivalent lookup works only by accident: its command literally is `claude`.
2. **`<M-p>` collides with LazyVim's LSP `<a-p>`** ("Prev Reference", applied buffer-locally on
   `LspAttach`). `<a-p>` and `<M-p>` are the same key to Neovim and a buffer-local map beats the
   global one, so in any LSP-attached buffer Alt+P was a silent no-op — while still hiding the float
   from inside the terminal buffer. Symptom: *"Alt+P collapses the Pi window but never opens it."*
   Fixed in `lua/plugins/pi.lua` with `opts.servers["*"].keys = { { "<a-p>", false } }`; the
   lspconfig spec declares `opts_extend = { "servers.*.keys" }`, so the entry is appended to
   LazyVim's and `rhs == false` cancels it. `]]` / `[[` keep the reference jumps. A plugin-level
   `keys = { { "<a-p>", false } }` does **not** work — that targets lazy.nvim's proxy-key list, a
   different mechanism.

**Optional herdr-pane mode** (same as Claude Code): `:PiHerdr on|off|toggle`, `NVIM_PI_HERDR=1` or
`vim.g.pi_herdr = true`. Pi runs in a herdr pane to the right (shared `lua/user/herdr_pane.lua`); `<M-p>`
jumps between the panes (herdr binds a direct `alt+p` → `herdr-pair-toggle pi alt+p`, forwarded unchanged
elsewhere); `<leader>ais`/`aip` submit via `herdr agent prompt` (a fresh pane gets 2.5 s to start; on
failure the prompt goes to the `+` register); `<leader>aik`/`aiR` close/reopen the pane. Ignored outside herdr.

**Approach**: Terminal wrapper (no dedicated Neovim plugin exists for pi). Pi's SDK and RPC mode could enable deeper integration later, but the terminal wrapper works well and mirrors the Claude Code pattern.

**Cross-Reference**: See `~/.dotfiles/pi/CLAUDE.md` for pi configuration

### herdr Agent Bridge

**Files**: `lua/user/herdr.lua` (module) + `lua/plugins/herdr.lua` (loader)
**Leader Mappings** (`<leader>ah*`): `t` pick target agent, `g` go to it, `r` paste `@file:line`,
`f` paste `@file`, `s`/`S` (visual) paste/submit selection, `d`/`D` paste buffer/line diagnostics,
`p` prompt with context (submits)

- Targets come from `herdr agent list` (same herdr workspace first, then same cwd); the last pick is
  remembered per Neovim session and re-validated before each send.
- **Paste** = `herdr pane send-text` wrapped in bracketed paste (`ESC[200~ … ESC[201~`) → lands in the
  agent's prompt box unsubmitted. **Submit** = `herdr agent prompt`.
- Paths are made relative to the *target agent's* cwd, so `@path` resolves for that agent.
- Works for any agent herdr tracks (Claude Code, Pi) — no plugin; complements the in-Neovim floats.

### Markdown Export (PDF / DOCX / print)

**Files**: `lua/user/md_export.lua` + `lua/plugins/md-export.lua`; script `print-md`; pandoc defaults
in the `pandoc` stow package (`~/.local/share/pandoc/defaults/md-{common,pdf,typst,docx}.yaml`,
`filters/{obsidian,mermaid}.lua`, `latex/hyphenation-is.tex`)
**Keymaps** (markdown buffers): `<leader>mv` live PDF preview toggle (zathura; every `:w` rebuilds),
`<leader>me` export PDF, `<leader>mx` export DOCX, `<leader>oP` print
**Commands**: `:MdExport pdf|docx|view`, `:PrintMd [--duplex --draft --gray]`

- All async (`vim.system`), errors show the pandoc/LaTeX tail in a notification.
- `lang: is` → Icelandic hyphenation and „quotes“; `[[wikilinks]]` → plain text; `> [!kind]` callouts →
  quote with bold Icelandic label; first `#` heading → document title.
- Exports land in `~/Documents/md-export/` (override `$MD_EXPORT_DIR`); previews in `~/.cache/md-preview/`.
- Preview (`--view`) compiles with **Typst** (~1 s) instead of LaTeX (~5 s); exports stay LaTeX
  (`print-md --typst` to switch). Typst runs with `--root=/` so vault images and the mermaid cache resolve.
- ```` ```mermaid ```` blocks are rendered by `mmdc` (cached by hash in `~/.cache/pandoc-mermaid/`).
  mmdc uses system Chrome via `~/.config/mermaid-puppeteer.json` (stow pkg `mermaid`).
- Hyphenation: TeX's Icelandic patterns don't know compound joints ("minn-ispunkt"); fewer hyphens
  overall + an exception list in `latex/hyphenation-is.tex` (`minnis-punkt …`). Add words there.

### Icelandic Prose Tools (GreynirCorrect + read-aloud)

**Files**: `lua/user/prose.lua` + `lua/plugins/prose.lua`; scripts `greynir-lint`, `read-aloud`
**Keymaps** (markdown/text/gitcommit buffers): `<leader>mg` Greynir check, `<leader>mG` toggle check on
save, `<leader>ma` apply suggestion under cursor, `<leader>mc` clear, `z=` on a Greynir diagnostic lists its suggestion first, then Vim spelling suggestions (plain `z=` elsewhere); `<leader>mr` read aloud from cursor
(visual: selection; again = stop), `<leader>ms` stop. Command `:Greynir [clear|toggle]`.

- GreynirCorrect (`uv tool install reynir-correct`) does a full parse — ≈1–2 s/page — so it never runs
  while typing. Spelling → HINT, grammar → WARN, source `greynir`; marks clear on the next edit.
- `greynir-lint` blanks out front matter, code, links, tags, list markers before checking (same length,
  so positions survive) and locates tokens by forward search (blank lines aren't in `Token.original`).
- read-aloud: piper, detects is/en per paragraph and translates other languages (Haiku → ollama);
  details and env vars in `local_bin/CLAUDE.md`. `READ_ALOUD_VOICE`, `READ_ALOUD_RATE`, `READ_ALOUD_TO`.

### Review, Reading & Dictation Add-ons (2026-12-02)

- **codediff.nvim** (`lua/plugins/codediff.lua`): `<leader>gR` / `:CodeDiff` — VSCode-style review of
  working-tree changes, stage/unstage/discard per hunk. For reviewing agent edits.
- **live-preview.nvim** (`lua/plugins/live-preview.lua`): `<leader>cp` / `:LivePreview start` — browser
  preview with KaTeX + Mermaid; replaces markdown-preview.nvim (disabled, unmaintained).
- **outline.nvim**: LazyVim extra `editor.outline` — `<leader>cs` heading/symbol sidebar.
- **Dictation** (`lua/user/dictate.lua`): `<M-v>` (normal/insert) toggles `voice-input --toggle`;
  second press transcribes (is/en auto) and inserts at the original cursor (read back via `wl-paste`).
- **render-markdown**: LSP completions for callouts/checkboxes; LaTeX rendering off (no utftex).
- **Built-ins**: `:Undotree`, `:DiffTool` (`packadd` in `options.lua`); `scrolloffpad = 1` keeps the
  cursor centred at end of file.
- **table-nvim** (`lua/plugins/table-nvim.lua`): markdown tables re-align as you type; `<Tab>`/`<S-Tab>`
  between cells, `<A-t>` new table, `<A-h>/<A-l>` add column, `<A-d>` delete column. Insert-row maps
  disabled (would shadow `<A-j>/<A-k>` move-line).
- **Zen** (`<leader>uz`): width 100 for prose.
- **obsidian.nvim** v3.16 already runs its in-process LSP (`gd`, `grr`, `grn`, completion). Picker is
  **snacks.picker** (`picker.name = "snacks.picker"` — the validator rejects `"snacks.pick"`), same as
  the rest of LazyVim; the old fzf prompt-shortening patch was removed (snacks has a separate input
  line and never calls `build_prompt`). `user/footnote_nav.lua` stays (upstream jumps ref→def only) and
  lists multiple references in `Snacks.picker.pick`. fzf-lua remains installed for CodeCompanion.
- **Python provider**: `pynvim-python` from `uv tool install pynvim` (uv-managed Python, survives
  system Python bumps — the old pip one pointed at a removed python3.13).

### Database UI (PostgreSQL Integration)

**File**: `lua/plugins/extend-dadbod.lua`
**Primary Keymap**: `<leader>D` (toggle DBUI)

**Features**:
- Full PostgreSQL 18 integration
- Connections via `~/.pgpass` (managed by `pass`)
- Saved queries in `~/.config/nvim/db_ui/`
- SQL completion via vim-dadbod-completion
- Auto-execute table helpers enabled

**Cross-Reference**: See `~/.dotfiles/ansible/DATABASE_SETUP.md` for credential setup

### Obsidian (Knowledge Management)

**File**: `lua/plugins/obsidian.lua`
**Vault**: `~/notes/bgovault/`
**Organization**: PARA method (Projects, Areas, Resources, Archives)

**Features**:
- Daily notes: `Journal/daily/` with template
- Inbox: `0.Inbox/` for new notes
- Completion: via blink.cmp
- Zettelkasten-style note IDs (timestamp + title)
- Daily note format: workdays only

**Wikilink Wrapping** (`<leader>o[` in visual mode):
- Select text → `<leader>o[` → searches vault for matching notes via `obsidian.search.resolve_note()`
- **Match found**: picker with existing notes, "Create new note", and "bare placeholder" options
- **No match**: inserts `[[text]]` as bare placeholder
- **Link format**: `[[note-id|selected text]]` when linking to existing note
- **Implementation**: `lua/user/vault_ops.lua` → `wrap_selection_as_placeholder()`

**Cross-Reference**: See `~/notes/bgovault/CLAUDE.md` for vault-specific context

### R Statistical Computing

**File**: `lua/plugins/extend-R.lua`
**Plugins**: R.nvim, cmp-r, neotest-testthat

**Features**:
- Full IDE for R
- REPL integration
- R completion engine
- Test runner via neotest
- Plot support

### LaTeX (Academic Writing)

**Plugin**: vimtex
**Integration**: TeX Live with Icelandic language support

**Features**:
- Compilation and preview
- Icelandic hyphenation
- PDF viewer integration

## Architecture

### LazyVim Foundation

This configuration extends LazyVim rather than replacing it:
- LazyVim provides sensible defaults
- Custom plugins in `lua/plugins/`
- Extensions use `opts` function pattern
- Never modify LazyVim core files

### Plugin Organization Pattern

**Naming Convention**:
- `extend-*.lua`: Extensions/overrides of LazyVim defaults
- `[name].lua`: Standalone plugin configurations
- `disabled.lua`: Disabled LazyVim default plugins (none currently — create when needed)

**Examples**:
- `extend-dadbod.lua`: Database UI configuration
- `obsidian.lua`: Standalone Obsidian integration

### Configuration Layers

1. **Core Config** (`lua/config/`)
   - `options.lua`: Editor settings (spell check, line numbers, etc.)
   - `keymaps.lua`: Global keymaps
   - `lazy.lua`: Plugin manager setup
   - `autocmds.lua`: Auto commands (Wayland env refresh, markdown `gx` link handler, Mermaid auto-PDF)

2. **Plugin Configs** (`lua/plugins/`)
   - Individual plugin configurations
   - LazyVim extensions
   - Custom integrations

3. **Filetype Configs** (`ftplugin/`)
   - Language-specific settings

4. **Lock File** (`lazy-lock.json`)
   - Plugin version pins
   - Updated on :Lazy sync

## Plugin Ecosystem

### AI & Completion (9 plugins)

- **claudecode.nvim**: Claude Code integration - primary AI (claude-code.lua)
- **codecompanion.nvim**: Secondary AI, local Ollama - "Zed AI" style (codecompanion.lua)
- **pi.lua**: Pi Coding Agent - minimal terminal AI (pi.lua)
- **blink.cmp**: Modern completion engine (fast, async)
- **blink.compat**: Compatibility layer for cmp sources
- **lazydev.nvim**: Lua LSP enhancement for Neovim development

### Database & Data (3 plugins)

- **vim-dadbod-ui**: Database UI (extend-dadbod.lua)
- **vim-dadbod**: Database interaction core
- **vim-dadbod-completion**: SQL completion

### File Navigation & Search (4 plugins)

- **snacks.picker**: Primary picker (LazyVim `snacks_picker` extra)
- **fzf-lua**: Kept for codecompanion (extend-fzf.lua); obsidian + footnote_nav moved to snacks.picker 2026-12-02; the fzf *extra* is not enabled
- **harpoon**: Quick file bookmarking (extend-harpoon.lua)
- **mini.files**: Modern file browser (extend-mini-files.lua)

### Markdown & Documentation (6 plugins)

- **obsidian.nvim**: Obsidian vault integration (obsidian.lua)
- **render-markdown.nvim**: Rich inline markdown rendering (extend-rendermarkdown.lua)
- **markdown.nvim**: Inline formatting keybindings — bold, italic, strikethrough, code (markdown-formatting.lua)
- **bullets.vim**: Smart bullet list handling (markdown-bullets.lua)
- **markdown-preview.nvim**: Live browser preview

### Language Support (7 plugins)

- **R.nvim**: R statistical computing IDE (extend-R.lua)
- **vimtex**: Comprehensive LaTeX support
- **nvim-lspconfig**: LSP configurations
- **nvim-treesitter**: Advanced syntax highlighting
- **nvim-treesitter-textobjects**: Smart text objects
- **nvim-treesitter-context**: Sticky context header
- **clangd_extensions.nvim**: Enhanced C/C++ features

### Testing (3 plugins)

- **neotest**: Universal testing framework
- **neotest-python**: Python test runner (pytest)
- **neotest-testthat**: R test runner (testthat)

### UI & Aesthetics (8 plugins)

- **catppuccin**: Primary color scheme (colorscheme.lua) - with transparency toggle
- **tokyonight.nvim**: Alternative theme
- **gruvbox.nvim**: Alternative theme (lazy)
- **lualine.nvim**: Status line
- **bufferline.nvim**: Buffer tabs
- **noice.nvim**: Enhanced UI (messages, cmdline, popups)
- **mini.icons**: Icon support
- **nvim-web-devicons**: File type icons

### Code Editing (9 plugins)

- **flash.nvim**: Enhanced motion (jump anywhere)
- **mini.surround**: Surround text operations (quotes, brackets)
- **mini.ai**: Enhanced text objects
- **mini.pairs**: Auto-pairs (brackets, quotes)
- **dial.nvim**: Enhanced increment/decrement (dates, booleans, etc.)
- **inc-rename.nvim**: LSP rename with preview
- **nvim-ts-autotag**: Auto-close HTML/JSX tags
- **yanky.nvim**: Enhanced yank/paste
- **grug-far.nvim**: Search and replace

### Development Tools (10 plugins)

- **mason.nvim**: LSP/tool installer
- **mason-lspconfig.nvim**: Mason-LSP bridge
- **conform.nvim**: Code formatting (black, ruff, prettier, etc.)
- **nvim-lint**: Linting engine
- **trouble.nvim**: Diagnostics list (extend-trouble.lua)
- **todo-comments.nvim**: TODO/FIXME highlighting
- **gitsigns.nvim**: Git integration (hunks, blame)
- **guess-indent.nvim**: Auto-detect indentation
- **ts-comments.nvim**: Smart comments
- **venv-selector.nvim**: Python virtual env selector

### Utility (7 plugins)

- **snacks.nvim**: UI components library (extend-snacks.lua)
- **which-key.nvim**: Keymap hints and documentation (extend-which-key.lua)
- **persistence.nvim**: Session management
- **plenary.nvim**: Lua utility library (dependency)
- **nui.nvim**: UI component library (dependency)
- **nvim-nio**: Async IO library (dependency)

### Snippets & Templates (2 plugins)

- **LuaSnip**: Snippet engine (extend-luasnip.lua)
- **friendly-snippets**: Snippet collection

**Custom Markdown Snippets** (`lua/snippets/markdown.lua`):

Obsidian daily note workflow snippets. Expand with `<C-K>` or `<C-L>`, tab through placeholders.

| Trigger | Output | Use |
|---------|--------|-----|
| `ct` | `14:30` | Bare time (current) |
| `tt` | `(🕛 14:30: text)` | Inline time stamp |
| `dt` | `(➕ 2026-03-27 14:30: text)` | Inline datetime stamp |
| `cdt` | `➕ 2026-03-27 14:30` | Bare creation datetime |
| `ctd` | `➕ 2026-03-27` | Bare creation date |
| `db` | `- 14:30 — text` | Dagbok journal entry |
| `dtbull` | `- text ➕ 2026-03-27 14:30` | Timed bullet |
| `dbull` | `- text ➕ 2026-03-27` | Date bullet |
| `dtask` | `- [ ] text ➕ 2026-03-27` | Task with creation date |
| `dtask<N>` | `- [ ] text ➕ today 📅 +N days` | Task + deadline (e.g. `dtask5`) |
| `dtask<N>h` | same, +N hours | Task + deadline hours |
| `dtask<N>m` | same, +N minutes | Task + deadline minutes |
| `stask<N>` | `- [ ] text ➕ today ⏳ +N days` | Task + scheduled start |
| `fstask<N>` | `- [ ] text ➕ today ⏳ +N 📅 deadline` | Full task (scheduled + deadline tab stop) |
| `deadl<N>` | `📅 2026-04-01` | Deadline date only |
| `sched<N>` | `⏳ 2026-04-01` | Scheduled date only |

All `<N>` triggers accept optional unit suffix: `d` (days, default), `h` (hours), `m` (minutes).
Shared helpers: `now_tt()`, `now_dt()`, `now_td()`, `unit_to_seconds()`, `future_date()`, `creation_date()`.

**Task emoji order**: `➕` (created) → `⏳` (scheduled) → `📅` (due). Matches obsidian-tasks-plugin conventions.

**Smart Dagbok Enter** (two files):
- `lua/plugins/extend-blink-cmp.lua` — Injects dagbok logic into blink.cmp's `<CR>` keymap chain (blink.cmp owns `<CR>` in insert mode via `preset = "enter"`). Custom function runs before `accept`/`fallback`: on `- HH:MM` lines creates new timestamped line, on empty `- HH:MM` clears line (offramp), otherwise falls through to completion accept or MiniPairs.
- `after/ftplugin/markdown.lua` — Normal mode `o` override (blink.cmp doesn't intercept `o`). Same dagbok logic, delegates to bullets.vim for non-dagbok lines.

### Special Purpose (3 plugins)

- **vim-kitty**: Kitty terminal integration
- **SchemaStore.nvim**: JSON schema support
- **cmake-tools.nvim**: CMake integration

## Custom Keymaps & Workflows

### Project-Specific File Finders

**GPS Library Work**:
- `<leader>fL`: Find files in GPS library (`~/work/projects/gpslibrary/`)
- `<leader>sL`: Grep GPS library files

**Dotfiles**:
- `<leader>fd`: Find dotfiles (searches `~/.dotfiles/`, `~/.config/`, `~/.local/`)
- `<leader>so`: Grep dotfiles

**General Work**:
- `<leader>fw`: Find work files (`~/work/`)
- `<leader>sO`: Grep work files (`~/work/`)

### Custom Toggles & UI

- `<leader>uo`: Toggle transparency (Catppuccin theme)
- `<leader>uN`: Toggle Noice UI (enhanced messages)
- `<M-m>`: Float terminal (works in normal and terminal mode)
- `<M-c>`: Toggle Claude Code
- `<M-p>`: Toggle Pi (secondary: `<C-M-p>`) — see the Pi Coding Agent section for the `<a-p>` LSP-collision gotcha
- `<M-tab>`: Switch to alternate buffer
- `<M-q>`: Delete buffer

### Modified LazyVim Defaults

**Window Management** (freed `<leader>w` for save):
- `<leader>w`: Save file (was window commands)
- `<leader>Wd`: Delete window (moved from `<leader>wd`)
- `<leader>Wm`: Zoom window toggle (moved from `<leader>wm`)

**Increment/Decrement** (tmux conflict):
- `<C-s>`: Increment (tmux uses `<C-a>`)
- `<C-x>`: Decrement

**Save Shortcuts**:
- `<M-w>`: Save file (works in all modes)
- `<leader>w`: Save file (normal mode)

### Enhanced Navigation

- `<C-d>`, `<C-u>`: Half-page scroll centered (zz)
- `n`, `N`: Search next/prev centered (zz)
- `*`, `#`, `g*`, `g#`: Search word under cursor centered (zz)
- `J`: Join lines preserving cursor position

### Markdown Link Following (gx)

**File**: `lua/config/autocmds.lua`
**Scope**: Markdown buffers only (FileType autocmd)

`gx` in markdown buffers resolves links in this priority:

1. **Wikilinks** `[[target]]` or `![[target]]` — resolves in vault (`~/notes/bgovault/`), opens in buffer
2. **Markdown links** `[text](path)` — if path is a readable local file, opens in buffer
3. **Relative paths** under cursor — if readable, opens in buffer
4. **URLs** (`https://...`) — opens with system handler (xdg-open)
5. **Fallback** — `vim.ui.open()` for anything else

Local files always open in the current Neovim window as a new buffer. Only URLs
and unresolvable paths go to the external system handler.

### Mermaid Diagram Workflow

**Keymap**: `<leader>mp` (Mermaid Preview)

**Workflow**:
1. Edit `.mmd` file in Neovim
2. Press `<leader>mp`
3. Auto-generates PDF (if needed) using mmdc
4. Opens in Zathura PDF viewer (detached process)

**Requirements**: mmdc (mermaid-cli), zathura, `~/.config/mermaid-puppeteer.json`

### Quick Editing

- `jk`: Exit insert/visual mode (`<ESC>` alternative)
- `<leader>r`: Replace word under cursor (interactive)
- `<leader>X`: Make current file executable (`chmod +x`)
- `<leader><CR>`: Source current file (`:so %`)

### Clipboard Operations

- `<leader>y`: Yank to system clipboard
- `<leader>Y`: Yank line to system clipboard
- `<leader>d`: Delete to black hole register (no yank)
- `p` (in visual): Paste without yanking replaced text

## Language-Specific Features

### Python

**LSP**: pyright (via mason)
**Formatting**: black, ruff (via conform.nvim)
**Linting**: ruff (via nvim-lint)
**Testing**: neotest-python (pytest integration)
**Virtual Env**: venv-selector.nvim

**Type Hints**: Required for projects (mypy compatibility)

### R

**IDE**: R.nvim (full REPL integration)
**Completion**: cmp-r
**Testing**: neotest-testthat
**Features**: Plot support, object inspection, help system

**Workflow**: Scientific computing, statistical analysis

### LaTeX

**Plugin**: vimtex
**Compilation**: Automatic on save (optional)
**Preview**: PDF viewer integration
**Language**: Icelandic + English support

### Markdown

**Rendering**: render-markdown.nvim (inline)
**Inline Formatting**: markdown.nvim (markdown-formatting.lua)
**Bullets**: bullets.vim (smart lists)
**Preview**: markdown-preview.nvim (browser)
**Integration**: Obsidian.nvim for vault files
**Link following**: `gx` opens local files in buffer, URLs externally (autocmds.lua)
**Diagrams**: Mermaid support via custom workflow
**Snippets**: LuaSnip markdown snippets for timestamps, tasks, journal entries (see Snippets section above)

**Inline Formatting Keybindings** (visual mode — select text first):

| Key | Action | Result |
|-----|--------|--------|
| `gsi` | Toggle italic | `*text*` |
| `gsb` | Toggle bold | `**text**` |
| `gss` | Toggle strikethrough | `~~text~~` |
| `gsc` | Toggle code | `` `text` `` |

Also works in normal mode (`gsi` wraps word). `ds`/`cs` to delete/change emphasis.

**Render-markdown Conceal Toggle**: `<leader>uc` toggles render-markdown on/off and resets conceallevel, revealing raw markdown delimiters (`~~`, `*`, `**`, etc.)

**Strikethrough Rendering**: render-markdown.nvim has no built-in strikethrough handler. A custom autocmd in `extend-rendermarkdown.lua` applies `@markup.strikethrough` extmarks via treesitter to render strikethrough styling while `~~` markers remain concealed. Requires tmux `smxx` terminal capability (see tmux CLAUDE.md).

### Lua

**LSP**: lua-language-server (via mason)
**Completion**: lazydev.nvim (Neovim API aware)
**Formatting**: stylua (via conform.nvim)

**Special**: Neovim config development optimized

### C/C++

**LSP**: clangd
**Extensions**: clangd_extensions.nvim
**Build**: cmake-tools.nvim

## Editor Settings

### Spell Checking

**Enabled**: Yes (by default)
**Languages**: Icelandic (is), American English (en_us)
**Setting**: `vim.opt.spelllang = "is,en_us"`

**Use Case**: Mixed Icelandic/English documentation and domain terms

### Visual Settings

- **Line Numbers**: Relative + absolute hybrid
- **Scroll Offset**: 20 lines (always show context)
- **Side Scroll**: 8 characters
- **Color Column**: 80 (visual line length guide)
- **Cursor Line**: Enabled
- **Terminal Colors**: Enabled (termguicolors)

### Indentation

**Auto-Detection**: guess-indent.nvim
**Respects**: .editorconfig, project conventions
**Default**: Varies by filetype

### Search

**Incremental**: Yes
**Highlight**: Managed per-session
**Case**: Smart case (lowercase = insensitive)

## File Structure Reference

```
.config/nvim/
├── init.lua                           # Entry point
├── lua/
│   ├── config/
│   │   ├── lazy.lua                  # LazyVim setup
│   │   ├── options.lua               # Editor options
│   │   ├── keymaps.lua               # Global keymaps
│   │   └── autocmds.lua              # Auto commands
│   └── plugins/
│       ├── claude-code.lua           # Claude Code integration
│       ├── codecompanion.lua         # CodeCompanion (local Ollama)
│       ├── extend-dadbod.lua         # Database UI
│       ├── extend-fzf.lua            # Fuzzy finder config
│       ├── extend-harpoon.lua        # File bookmarks
│       ├── extend-lspconfig.lua      # LSP overrides
│       ├── extend-luasnip.lua        # Snippets config
│       ├── extend-mini-files.lua     # File browser
│       ├── extend-R.lua              # R IDE config
│       ├── extend-rendermarkdown.lua # Markdown rendering
│       ├── extend-snacks.lua         # UI components
│       ├── extend-treesitter.lua     # Treesitter config
│       ├── extend-trouble.lua        # Diagnostics
│       ├── extend-ui.lua             # UI tweaks
│       ├── extend-which-key.lua      # Keymap help
│       ├── extend-windows.lua        # Window management
│       ├── obsidian.lua              # Obsidian vault
│       ├── colorscheme.lua           # Theme config
│       ├── floaterminal.lua          # Terminal config
│       ├── guess-indent.lua          # Indent detection
│       ├── languages.lua             # Language configs
│       ├── markdown-bullets.lua      # Bullet lists
│       ├── markdown-formatting.lua   # Inline formatting (bold/italic/strikethrough/code)
│       ├── pi.lua                    # Pi agent loader (hooks into snacks)
│   └── user/
│       ├── pi.lua                     # Pi Coding Agent terminal integration
│       ├── vault_ops.lua              # Vault wikilink wrapping, placeholder linking, Claude terminal send
│       ├── footnote_nav.lua           # Footnote navigation (jump ref↔def, used by smart_action patch)
│       └── obsidian_pdf.lua           # PDF integration for Obsidian
│   └── snippets/
│       └── markdown.lua              # Obsidian daily note snippets (timestamps, tasks, journal)
├── after/
│   └── ftplugin/
│       └── markdown.lua              # Smart Dagbok continuation (overrides bullets.vim)
├── lazy-lock.json                     # Plugin version lock file
├── lazyvim.json                       # LazyVim config
├── db_ui/                             # Database UI saved queries
├── ftplugin/                          # Filetype-specific configs
├── spell/                             # Spell dictionaries
└── .neoconf.json                      # Project-local LSP config
```

## Development Guidelines

### Adding New Plugins

1. **Create Config File**:
   ```lua
   -- lua/plugins/my-plugin.lua
   return {
     "author/plugin-name",
     event = "VeryLazy",  -- or other lazy-loading trigger
     config = function()
       require("plugin-name").setup({
         -- configuration here
       })
     end,
   }
   ```

2. **For LazyVim Extensions** (use extend-* pattern):
   ```lua
   -- lua/plugins/extend-something.lua
   return {
     "LazyVim/plugin-name",
     opts = function(_, opts)
       -- Modify opts table
       return opts
     end,
   }
   ```

3. **Install**: Run `:Lazy sync`

4. **Document**: Update this CLAUDE.md file

### Modifying LazyVim Defaults

**Never**: Edit LazyVim core files
**Always**: Override in `lua/plugins/extend-*.lua`

**Pattern**:
```lua
return {
  "original/plugin",
  opts = function(_, opts)
    -- opts contains LazyVim defaults
    -- modify and return
    opts.new_option = "value"
    return opts
  end,
}
```

### Custom Keymaps

**Global Keymaps**: Add to `lua/config/keymaps.lua`
**Plugin Keymaps**: Add to plugin config file
**Documentation**: Update `extend-which-key.lua` for discoverability

**Conventions**:
- `<leader>`: Commands and actions
- `<M-key>`: Toggles and quick access (Alt/Meta)
- `<C-key>`: Editor operations (Ctrl)

### Removing Plugins

**LazyVim Default**: Add to `disabled.lua`
```lua
return {
  { "plugin/name", enabled = false },
}
```

**Custom Plugin**: Delete config file, run `:Lazy clean`

**Always**: Update this CLAUDE.md

### Testing Changes

1. **Syntax Check**: Source file with `<leader><CR>` (`:so %`)
2. **Plugin Sync**: `:Lazy sync`
3. **LSP Check**: `:LspInfo`, `:Mason`
4. **Health Check**: `:checkhealth`
5. **Full Test**: Restart Neovim

## Installation & Build

**Method**: Built from source via Ansible
**Role**: `development` (see `~/.dotfiles/ansible/roles/development/tasks/main.yml`)
**Source Directory**: `~/Downloads/git/neovim`
**Branch**: master (nightly; detached HEAD at build time)
**Build Type**: RelWithDebInfo
**Install Location**: `/usr/local/bin/nvim`

**Dependencies Installed**:
- Build essentials (cmake, ninja, gettext, etc.)
- Tree-sitter CLI (via npm)
- LSP servers (via Mason in Neovim)
- pynvim (Python provider)

**Deployment**: Stow-managed from `~/.dotfiles/neovim/`

## Common Operations

### Plugin Management

```vim
:Lazy                  " Open plugin manager
:Lazy sync             " Update and install plugins
:Lazy clean            " Remove unused plugins
:Lazy profile          " Profile startup time
```

### LSP Operations

```vim
:LspInfo               " LSP client status
:Mason                 " Open Mason installer
:MasonUpdate           " Update Mason registry
```

### Database Operations

```vim
:DBUI                  " Toggle database UI
:DBUIToggle            " Same as above
<leader>D              " Keymap for DBUI toggle
```

### Obsidian Operations

**Command format**: `legacy_commands = false` — use space-separated format, NOT PascalCase.

```vim
" New format (correct):
:Obsidian today          " Open today's daily note
:Obsidian new            " Create new note
:Obsidian search         " Search vault
:Obsidian quick_switch   " Quick note switcher
:Obsidian backlinks      " Show backlinks
:Obsidian tags           " Search tags
:Obsidian template       " Insert from template
:Obsidian rename         " Rename note
:Obsidian paste_img      " Paste image

" OLD format (will NOT work):
" :ObsidianToday, :ObsidianNew, :ObsidianQuickSwitch, etc.
```

**API notes** (obsidian.nvim v3.15+):
- Actions moved: `require("obsidian").actions.toggle_checkbox()` (was `util.toggle_checkbox`)
- Actions moved: `require("obsidian").actions.smart_action()` (was `util.smart_action`)
- Global state: Use `Obsidian.opts`, `Obsidian.workspace` (not `client.opts`, `client.dir`)
- Callbacks: No longer receive `client` as first argument — `client` is deprecated, will be removed in 4.0.0

### Testing

```vim
:Neotest               " Open test UI
:Neotest run           " Run nearest test
:Neotest summary       " Show test summary
```

### Health Checks

```vim
:checkhealth           " Full health check
:checkhealth nvim      " Neovim core health
:checkhealth lsp       " LSP health
```

## Cross-References

- **Main Dotfiles**: `~/.dotfiles/CLAUDE.md` - Overall system context
- **Ansible Development**: `~/.dotfiles/ansible/roles/development/` - Build/install procedures
- **Database Setup**: `~/.dotfiles/ansible/DATABASE_SETUP.md` - PostgreSQL credential management
- **System Config**: `~/.dotfiles/system/CLAUDE.md` - Hardware and system-level configs
- **Obsidian Vault**: `~/notes/bgovault/CLAUDE.md` - Knowledge management context
- **LazyVim Docs**: https://lazyvim.github.io/ - Official LazyVim documentation

## Important Notes

### Configuration Management

**Source**: `~/.dotfiles/neovim/.config/nvim/` (Stow source)
**Deployed**: `~/.config/nvim/` (symlinked)
**Edit**: Always edit source files in dotfiles repo, not deployed location

### Database Integration

**Connections**: Managed via `~/.pgpass`
**Credential Source**: GPG-encrypted `pass` store (`~/.password-store/`)
**Update Script**: `update-pgpass` (regenerates `.pgpass` from pass)
**PostgreSQL Version**: 18

See: `~/.dotfiles/ansible/DATABASE_SETUP.md`

### Obsidian Integration

**Vault**: `~/notes/bgovault/` (PARA organization)
**Auto-Sync**: Not configured (manual git workflow)
**Daily Notes**: Workdays only, with template
**New Notes**: Go to `0.Inbox/` by default

### Spell Checking

**Languages**: Icelandic (is) + American English (en_us)
**Context**: Scientific work with Icelandic domain terms, personal projects in Icelandic
**Custom Dictionary**: `spell/` directory for project-specific terms

### Mermaid Diagrams

**Files**: `.mmd` extension
**Compilation**: mmdc (mermaid-cli via npm)
**Config**: `~/.config/mermaid-puppeteer.json`
**Viewer**: Zathura (PDF)
**Keymap**: `<leader>mp`

### Performance

**Startup Time**: ~50-80ms (lazy loading enabled)
**Plugin Count**: 75+ plugins (most lazy-loaded)
**LSP Servers**: Installed on-demand via Mason
**Optimization**: Lazy-loading; dead specs pruned 2026-12-02

---

**Created**: 2025-10-05
**Neovim Version**: v0.13.0-dev (nightly, built from source; rebuilt 2026-12-02)
**Base Framework**: LazyVim
**Primary Use Cases**: Scientific computing (GPS/GNSS), Knowledge management (Obsidian), Multi-language development
**Context Level**: Plugin-specific guidance for Neovim configuration

---

*Last reviewed: 2026-12-02*
