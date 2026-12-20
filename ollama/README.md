# Ollama Configuration

Stow-managed Ollama environment configuration for local AI models.

## Hardware Constraints

- **GPU**: NVIDIA RTX 2000 Ada (8GB VRAM)
- **RAM**: 64GB
- **VRAM sweet spot**: Models up to ~7B (Q4) fit fully in GPU — fast inference
- `deepseek-coder-v2:16b` (8.9 GB) spills to RAM — usable but noticeably slower
- `OLLAMA_MAX_LOADED_MODELS=2` allows embedding model + one main model simultaneously
- `OLLAMA_KEEP_ALIVE=5m` — models stay loaded 5 min after last request
- Avoid frequent swaps between 16B and 7B models

## Configuration

Environment variables in `.config/environment.d/ollama.conf`:
- `OLLAMA_NUM_GPU=20` — GPU layers for optimal performance
- `OLLAMA_MAX_LOADED_MODELS=2` — Allow concurrent models (e.g., embedding + chat)
- `OLLAMA_FLASH_ATTENTION=true` — Performance optimization
- `OLLAMA_KEEP_ALIVE=5m` — Keep models loaded for 5 minutes
- `OLLAMA_HOST=127.0.0.1:11434` — Local-only access

## Installation

```bash
cd ~/.dotfiles
stow ollama
```

## Model Inventory

Measured 2026-12-19 on the RTX 2000 Ada (8 GB). A model runs at Ollama's default window of 4096
tokens unless its Modelfile sets `num_ctx`; the `-32k` and `-8k` names are copies with an explicit
window (`pil --ctx MODEL` makes one, sharing the weights). Pi's `/locals` reads this table:
keep each row as `| `model` | in use | category | use |`.

| Model | In use | Category | Use |
|-------|--------|----------|-----|
| `nemotron-3.5-bolt-e4b-32k` | 3.8 GB, all GPU | Agent (default for `pil`) | Coding agent, SQL, tools; 41 tok/s |
| `gemma-4-e4b-heretic-32k` | 3.3 GB, all GPU | Unrestricted | Abliterated Gemma 4 E4B; tools still work; 44 tok/s |
| `qwen3.5-32k` | 7.3 GB, 16% on CPU | General | Chat, analysis, translation, images; 28 tok/s |
| `ornith-1.5-32k` | 7.3 GB, 16% on CPU | Agent, reasoning | Agentic coding, images; 28 tok/s |
| `robit/ornith-1.5-obliterated-32k` | 7.3 GB, 16% on CPU | Unrestricted | Abliterated Ornith 1.5; 27 tok/s |
| `mimo-v2.6-32k` | 7.3 GB, 16% on CPU | Everyday assistant | Needs thinking on: it invents tool calls otherwise |
| `granite4.2-8k` | 6.6 GB, all GPU | Light general | Light general work; 33 tok/s |
| `llama3.1-8k` | 5.3 GB, all GPU | Light chat | Chat and small tasks; 32 tok/s |
| `deepseek-r1:8b` | 5.2 GB | Reasoning | Math, logic, step-by-step (`ai-reason`) |
| `qwen2.5-coder:7b` | 4.7 GB | Coding | Autocomplete only: calls tools badly |
| `qwen3-embedding:0.6b` | 639 MB | Embeddings | Multilingual, 32K chunks; needs a re-index before it replaces mxbai |
| `mxbai-embed-large` | 669 MB | Embeddings | English, 512-token chunks |

The bare pulls behind the copies stay installed as bases (`qwen3.5:latest`, `ornith-1.5:9b`, the
`hf.co/…` files): Ollama shares their weights, so they cost no disk. Removed 2026-12-19 as
superseded: `hermes3:8b`, `qwen3:8b`, `llama3.2:3b`, `ornith-16k`, `dolphin-llama3:8b`,
`moondream`, `deepseek-coder-v2:16b`.

## Model Routing

Context-based model selection rules, encoded in shell aliases and Crush provider config. In Pi, use
`pil <model>` (`local_bin/pi-local`): it gives the model a lean prompt, a real window and a
`models.json` entry.

| Context | Model | Why |
|---------|-------|-----|
| **Quick Q&A / drafts, coding** | `nemotron-3.5-bolt-e4b-32k` | Fastest capable model, 3.8 GB, best coding agent in the task test (`ai-fast`, `ai-heavy`) |
| **General chat / analysis / translation** | `qwen3.5-32k` | Best all-round base, strongest multilingual coverage (incl. Farsi) |
| **Reasoning / math / logic** | `deepseek-r1:8b` | Chain-of-thought with thinking tokens (`ai-reason`) |
| **Autocomplete** | `qwen2.5-coder:7b` | Fill-in-the-middle, which the newer agent models lack |
| **Image understanding** | `ornith-1.5-32k` | Reads images; 7.3 GB (`ai-vision`) |
| **Unrestricted** | `gemma-4-e4b-heretic-32k` | 3 of 100 refusals (was 99), no measured knowledge loss |
| **Embeddings / RAG** | `mxbai-embed-large` | English, short chunks. `qwen3-embedding:0.6b` once re-indexed |

### Gaps (no local model needed)

- **Structured JSON output** — `qwen3.5-32k` supports it natively
- **Long document processing** — `qwen3.5-32k` has 32K context, sufficient for most
- **Speech-to-text** — handled by `faster-whisper` (not Ollama)
- **Dedicated Farsi translation** — `qwen3.5` handles it well; for critical work, use cloud APIs

## Shell Aliases

Defined in `zsh/.config/zsh/aliases.zsh`:

```bash
ai            # Default: qwen3.5 (general)
ai-fast       # Quick: llama3.2:3b
ai-code       # Coding: qwen2.5-coder:7b
ai-reason     # Reasoning: deepseek-r1:8b
ai-translate  # Translation: qwen3.5 with translation system prompt
ai-vision     # Vision: moondream
ai-heavy      # Heavy coding: deepseek-coder-v2:16b
```

## Usage

```bash
# Direct usage
ollama run qwen3.5
ollama run qwen2.5-coder:7b

# Service management
sudo systemctl status ollama
sudo systemctl restart ollama
```

## Integration

- **Crush TUI**: Configured as `ollama` provider in `crush.json` (OpenAI-compatible API at localhost:11434/v1/)
- **avante.nvim**: Local AI coding assistance in Neovim
- **Shell aliases**: Context-based model selection via `ai-*` commands
