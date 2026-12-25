# Pi models: background and plan details

Moved out of `AGENTS.md` (2026-12-25), which every Pi session loads. Read this before changing a model, provider or agent
lane. The dates say when a thing was checked; probe again if it matters.

## Changing a model

- Paths here are relative to `pi/.config/pi/agent/` in the dotfiles.
- Agent models live in `agents/*.md`. After a change run `scripts/sync-roster.py --write` (updates
  `extensions/model-discovery.ts`), then update the agent table in `AGENTS.md`.
- bgovault pins its own: `~/notes/bgovault/.pi/settings.json` (`subagents.agentOverrides`) and `.pi/agents/*.md`. On
  2026-12-20 a global edit alone still ran on GLM-5.3 there. Verify with a one-line `scout` probe that returns its model id.
- New model: edit `models.json` (reloads live through `/model`).
- **Do not redefine a built-in provider's models.** A `models` array merges by `id`, so a custom entry replaces the built-in
  one and loses its `compat` and `maxTokens`. That once capped DeepSeek at 32.8K output. Use `modelOverrides` to adjust a
  model, and omit `models` to inherit Pi's catalog.
- A listed model is not always one the plan allows. Send a one-line prompt before you rely on it.

## Subscriptions

| Pool | Models in use | Limits |
|------|---------------|--------|
| OpenAI Codex (company seat) | GPT-6.3 Astra, GPT-6 Astra (272K), GPT-6.1 Sol (500K), GPT-6 Luna | seat quota, `/usage` |
| GLM Coding Pro (z.ai, to 2027-10-18) | GLM-5.4, GLM-5.3, GLM-5.3 Flash | one weekly limit |
| Kimi (Moderato) | K3.1 Pro (256K), K2.8 as `kimi-for-coding` (1M) | 5-hour window; `k3.1-pro-highspeed` needs a higher plan |

GitHub Copilot is being retired (2026-10-16) and no agent uses it. If it returns, treat it as an extra pool.

**Billing:** the `cost` in `models-store.json` is a catalogue list price and is nonzero for Codex, Kimi and `zai` too.
`models.json` overrides the Kimi cost to zero and K3.1 Pro to 256K. Whether a lane is $0 follows from the provider and plan
in the table above, not from that field.

Metered, per million tokens in/out: DeepSeek V4.1 Flash about $0.30/$1.20, DeepSeek V4 Pro about $1.32/$3.96.

**Why the pools are spread:** on 2026-10-16 one exhausted Kimi window stopped six agents at once.

## GLM Coding Plan

- One subscription, one key (`pass tokens/zhipu_api_key`). It must be a **Coding Plan key**: one from the site's "API Keys"
  page is pay-as-you-go and answers `429 code 1113` ("Insufficient balance").
- `zai/…` (`api.z.ai/api/coding`) and `zai-coding-cn/…` are the same plan through two addresses.
- `glm-5.3-highspeed` is not included: `429 code 1311`, and retrying never helps (2026-10-17). `glm-5.4-flash` does not
  exist: `code 1211`.
- Credits = `(input × in + cached × cache + output × out) / 10,000`. GLM-5.4 is 4.6 / 1.1 / 16 and GLM-5.3 is
  6.9 / 1.7 / 24, so 5.4 costs two thirds as much per token. Outside Mon–Fri 06:00–10:00 UTC usage is charged at 50%
  (<https://docs.z.ai/devpack/overview>, 2026-12-20).
- scout, deep-scout, researcher and docs-writer moved to GLM-5.4 on 2026-12-20. GLM-5.3 is the fallback if 5.4 turns out
  heavier per task.

## What a subagent can call (`pi-subagents` 0.91.0, `docs/agents.md`)

Read from the docs on 2026-12-25; no MCP child has been launched here.

| Capability | Foreground (`async: false`) | Background (default) |
|---|---|---|
| Built-in tools (`read`, `bash`, `edit`, …) | yes | yes |
| Extension tools (`vault_lookup`, `web_fetch`, `web_search`) | only if the agent loads the extension itself | yes |
| Servers in Pi's `mcp.json`, as `mcp:server/tool` | yes, if selected | yes, if selected |
| Servers an extension registers | only if the agent loads that extension | yes, if selected |

- An agent's `tools:` list is strict: it must name the tool, and naming a tool does not load the extension behind it.
- No global or vault agent selects an `mcp:` tool today. The 2026-10-16 finding that `mcp:` never works came from an older
  setup with `pi-mcp-adapter`.
- Guards reach foreground children only through `extensions/subagent-guards.ts` (H-036). A new guard extension must be added
  to its `GUARDS` list. Children on external CLI runners or other machines are not covered.
- Zotero also has a local HTTP API on `localhost:23119`, which works through `bash`.

## Why `enricher` runs on DeepSeek V4 Pro (agreed 2026-09-19)

Enrichment is high-volume prose, where the costly failure is invention, not shallow reasoning. Audits of batch-enriched notes
found an invented death, a death date eight weeks off and inflated roles. Improve the rules in the agent's prompt rather than
changing the model. Use `worker` for a transcript that needs reasoning across documents.

## Local models

Measurements and setup: "Local Models" in `CLAUDE.md` next to this file. Inventory: `ollama/README.md`.
`/private` picks the first registered model in `LOCAL_MODELS` in `extensions/mode-router.ts` (Qwen 3.5 first). With no
local model active it blocks the prompt; summaries are cancelled unless the model is confirmed local, and branch summaries
are off. Tests: `harness/test-mode-router.mjs`; reasons: pi-0038 to pi-0040. Switching on network loss is off there
(`AUTO_SWITCH_ON_OFFLINE = false`), because short VPN or DNS drops used to swap the model mid-session.
