-- CodeCompanion.nvim - local (Ollama) AI chat + inline edits, plus Claude Code /
-- Kimi as ACP agents (<leader>CA / <leader>CK)
--
-- Philosophy: "Like Zed AI" - chat + quick edits with deep Neovim integration.
-- Kept over Avante (removed 2026-12-02). Keybindings use <leader>C* to stay
-- clear of Claude Code (<leader>ac*) and Pi (<leader>ai*).

return {
  "olimorris/codecompanion.nvim",
  dependencies = {
    "nvim-lua/plenary.nvim",
    "nvim-treesitter/nvim-treesitter",
    -- Uses your existing fzf-lua for pickers (no telescope needed)
    "ibhagwan/fzf-lua",
    {
      "MeanderingProgrammer/render-markdown.nvim",
      ft = { "markdown", "codecompanion" },
    },
  },
  event = "VeryLazy",

  opts = {
    -- Interaction configuration (was `strategies`, renamed upstream)
    interactions = {
      -- Chat strategy (main interaction mode)
      chat = {
        adapter = "ollama",
        roles = {
          llm = "CodeCompanion",
          user = "Benedikt",
        },
        -- Keymaps within chat buffer
        keymaps = {
          close = { modes = { n = "q", i = "<C-c>" } },
          stop = { modes = { n = "<C-c>" } },
        },
      },
      -- Inline strategy (quick edits in buffer)
      inline = {
        adapter = "ollama",
      },
      -- Agent strategy (tool execution)
      agent = {
        adapter = "ollama",
      },
    },

    -- Adapter configurations (upstream splits them into http = API models,
    -- acp = whole coding agents spoken to over the Agent Client Protocol)
    adapters = {
      http = {
        -- Ollama (local, free) — the default for chat/inline
        ollama = function()
          return require("codecompanion.adapters").extend("ollama", {
            env = {
              url = "http://127.0.0.1:11434",
            },
            schema = {
              model = {
                default = "llama3.1:8b",
              },
            },
          })
        end,
      },
      -- ACP agents run as subprocesses:
      --   claude_code → `claude-agent-acp` (npm i -g @agentclientprotocol/claude-agent-acp).
      --                 Uses the existing `claude` login (~/.claude); no token needed.
      --                 For a long-lived token instead: `claude setup-token`, store it in
      --                 pass, then extend the adapter with
      --                 env = { CLAUDE_CODE_OAUTH_TOKEN = "cmd:pass show <path> | head -1" }
      --                 — never put the token itself in this file.
      --   kimi_cli    → `kimi acp` (uv tool kimi-cli, already logged in)
      -- Both are built-in presets, so nothing to configure here.
    },

    -- Display settings
    display = {
      chat = {
        -- Window configuration
        window = {
          layout = "vertical", -- vertical split (like Claude Code)
          width = 0.45, -- 45% width
          height = 0.8,
          border = "rounded",
          opts = {
            winblend = 30, -- Match your transparency preference
          },
        },
        -- Show token count
        show_token_count = true,
        -- Show settings in chat
        show_settings = false,
      },
      inline = {
        diff = {
          enabled = true,
          priority = 130,
        },
      },
      action_palette = {
        provider = "fzf_lua", -- Use your existing fzf-lua
      },
    },

    -- Slash commands (/ in chat)
    -- These inject context into the conversation
    slash_commands = {
      ["buffer"] = {
        opts = {
          provider = "fzf_lua",
        },
      },
      ["file"] = {
        opts = {
          provider = "fzf_lua",
        },
      },
      ["help"] = {
        opts = {
          provider = "fzf_lua",
        },
      },
    },

    -- Opts for the chat buffer
    opts = {
      -- Log level
      log_level = "ERROR",
      -- Send code output to chat
      send_code = true,
    },
  },

  -- Keybindings - using <leader>C* to avoid conflicts
  keys = {
    -- ACP agents in a CodeCompanion chat (full agents: tools, edits, permissions)
    {
      "<leader>CA",
      "<cmd>CodeCompanionChat adapter=claude_code<cr>",
      desc = "CodeCompanion: Claude Code (ACP) chat",
      mode = { "n", "v" },
    },
    {
      "<leader>CK",
      "<cmd>CodeCompanionChat adapter=kimi_cli<cr>",
      desc = "CodeCompanion: Kimi (ACP) chat",
      mode = { "n", "v" },
    },
    -- Chat toggle (main interaction)
    {
      "<leader>Cc",
      "<cmd>CodeCompanionChat Toggle<cr>",
      desc = "CodeCompanion: Toggle Chat",
      mode = { "n", "v" },
    },
    -- Add selection to chat
    {
      "<leader>Ca",
      "<cmd>CodeCompanionChat Add<cr>",
      desc = "CodeCompanion: Add to Chat",
      mode = "v",
    },
    -- Inline edit (quick edits in buffer)
    {
      "<leader>Ci",
      "<cmd>CodeCompanion<cr>",
      desc = "CodeCompanion: Inline Edit",
      mode = { "n", "v" },
    },
    -- Action palette (all available actions)
    {
      "<leader>Cp",
      "<cmd>CodeCompanionActions<cr>",
      desc = "CodeCompanion: Action Palette",
      mode = { "n", "v" },
    },
    -- Quick commands
    {
      "<leader>Ce",
      "<cmd>CodeCompanion /explain<cr>",
      desc = "CodeCompanion: Explain Code",
      mode = "v",
    },
    {
      "<leader>Cf",
      "<cmd>CodeCompanion /fix<cr>",
      desc = "CodeCompanion: Fix Code",
      mode = "v",
    },
    {
      "<leader>Ct",
      "<cmd>CodeCompanion /tests<cr>",
      desc = "CodeCompanion: Generate Tests",
      mode = "v",
    },
    -- Buffer context
    {
      "<leader>Cb",
      function()
        -- Send current buffer to chat with context
        vim.cmd("CodeCompanionChat")
        vim.defer_fn(function()
          vim.api.nvim_feedkeys("/buffer\n", "n", false)
        end, 100)
      end,
      desc = "CodeCompanion: Chat with Buffer",
    },
  },

  config = function(_, opts)
    require("codecompanion").setup(opts)
  end,
}
