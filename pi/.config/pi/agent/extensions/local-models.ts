/**
 * Local models: switch between them, and read what each is for, inside Pi.
 *
 *   Ctrl+0  /local   the default local model (the "local" tier in model-tiers.ts)
 *   Ctrl+8            next local model
 *   Ctrl+9            previous local model
 *   /locals           every local model: window, memory, speed, and what it is for
 *
 * The documentation is not stored here. /locals reads the "Model Inventory" table in
 * ollama/README.md, the same table the shell aliases and Crush are documented with, so
 * there is one copy to keep true.
 *
 * Cycling offers only models with an explicit window in their name (-32k, -8k) and an entry
 * in models.json. A bare pull runs at Ollama's default of 4096 tokens, and pi keeps a
 * 4096-token safety margin inside the declared window, so such a model would get a
 * one-token reply. `pil <model>` (local_bin/pi-local) makes a copy with a real window and
 * registers it.
 *
 * A full Pi session carries a prompt of about 26K tokens, which leaves a 32K local model
 * almost nothing to answer with. For real work in a local model, start a lean session:
 * `pil <model>`. That launcher loads this extension too, so these keys work there.
 */

import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { readFileSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const PROVIDER = "ollama";
const OLLAMA = "http://localhost:11434";

type LocalModel = { id: string; inUse: string; category: string; use: string };

// jiti defines __filename; plain Node ESM does not.
declare const __filename: string | undefined;

// The inventory sits in the same repository as this file:
// <dotfiles>/pi/.config/pi/agent/extensions/ -> <dotfiles>/ollama/README.md.
// Anchoring on the file itself, through its stow symlink, needs no environment variable:
// ~/.config/pi/agent is a real directory with stowed files inside it.
export function inventoryPath(): string {
  try {
    const here = typeof __filename !== "undefined" ? __filename : fileURLToPath(import.meta.url);
    const dotfiles = resolve(dirname(realpathSync(here)), "..", "..", "..", "..", "..");
    return join(dotfiles, "ollama", "README.md");
  } catch {
    return join(homedir(), ".dotfiles", "ollama", "README.md");
  }
}

export function readInventory(path: string = inventoryPath()): LocalModel[] {
  let text: string;
  try {
    text = readFileSync(path, "utf8");
  } catch {
    return [];
  }
  const start = text.indexOf("## Model Inventory");
  if (start < 0) return [];
  const end = text.indexOf("\n## ", start + 1);
  const section = text.slice(start, end < 0 ? undefined : end);
  const models: LocalModel[] = [];
  for (const line of section.split("\n")) {
    const m = line.match(/^\|\s*`([^`]+)`\s*\|\s*(.*?)\s*\|\s*(.*?)\s*\|\s*(.*?)\s*\|\s*$/);
    if (m) models.push({ id: m[1], inUse: m[2], category: m[3], use: m[4] });
  }
  return models;
}

// Embedding and autocomplete models are documented, but there is nothing to switch to.
export function isChatModel(m: LocalModel): boolean {
  return !/embedding|autocomplete/i.test(`${m.category} ${m.use}`);
}

export function hasRealWindow(id: string): boolean {
  return /-\d+k(?::|$)/.test(id);
}

export function windowOf(id: string): string {
  const m = id.match(/-(\d+)k(?::|$)/);
  return m ? `${m[1]}K window` : "Ollama's default 4096";
}

// The inventory names a model without its :latest tag; models.json and ctx.model carry it.
export const baseName = (id: string): string => id.replace(/:latest$/, "");

// Which entry cycling reaches: one step by dir from the current model, or the first
// (dir 1) / last (dir -1) when the session is not on a local model. -1 means not found.
export function nextIndex(current: string | undefined, ids: string[], dir: 1 | -1): number {
  const i = current ? ids.map(baseName).indexOf(baseName(current)) : -1;
  const from = i < 0 ? (dir > 0 ? -1 : 0) : i;
  return (from + dir + ids.length) % ids.length;
}

async function ollamaStatus(): Promise<string> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 1500);
  try {
    const res = await fetch(`${OLLAMA}/api/ps`, { signal: controller.signal });
    const data = (await res.json()) as { models?: { name: string }[] };
    const loaded = (data.models || []).map((m) => m.name);
    return loaded.length ? `Ollama: running, loaded ${loaded.join(", ")}` : "Ollama: running, nothing loaded";
  } catch {
    return "Ollama: not running (ollama serve)";
  } finally {
    clearTimeout(timer);
  }
}

export default function (pi: ExtensionAPI) {
  function registered(ctx: any, id: string) {
    const find = ctx.modelRegistry?.find?.bind(ctx.modelRegistry);
    if (!find) return undefined;
    return find(PROVIDER, id) ?? find(PROVIDER, `${id}:latest`);
  }

  // Models that can serve a Pi session: chat, a real window, registered.
  function switchable(ctx: any): LocalModel[] {
    return readInventory().filter((m) => isChatModel(m) && hasRealWindow(m.id) && !!registered(ctx, m.id));
  }

  async function cycle(ctx: any, dir: 1 | -1) {
    const models = switchable(ctx);
    if (!models.length) {
      ctx.ui.notify(
        "❌ No local model is ready. `pil` prepares one: a real window and a models.json entry.",
        "error"
      );
      return;
    }
    const cur = ctx.model as { provider?: string; id?: string } | undefined;
    const next = models[nextIndex(cur && cur.provider === PROVIDER ? cur.id : undefined, models.map((m) => m.id), dir)];
    const ok = await pi.setModel(registered(ctx, next.id));
    ctx.ui.notify(
      ok
        ? `🖥 ${next.id} — ${next.use}\n   ${windowOf(next.id)}, ${next.inUse}. Ctrl+8 next, Ctrl+9 back, /locals for all.\n   Full Pi's prompt is ~26K tokens: for real work, run pil ${next.id}`
        : `❌ Failed to switch to ${next.id}`,
      ok ? "info" : "error"
    );
  }

  pi.registerCommand("locals", {
    description: "Local models: window, memory, speed and what each is for. Ctrl+8 / Ctrl+9 cycle them",
    handler: async (_args: any, ctx: any) => {
      const all = readInventory();
      if (!all.length) {
        ctx.ui.notify(
          `Could not read the local model inventory: ${inventoryPath()} ("Model Inventory").`,
          "error"
        );
        return;
      }
      const cur = ctx.model as { provider?: string; id?: string } | undefined;
      const lines: string[] = ["## Local models (Ollama, this GPU)", ""];
      const rest: string[] = [];
      for (const m of all) {
        if (!isChatModel(m)) {
          rest.push(`${m.id} (${m.category.toLowerCase()})`);
          continue;
        }
        const active = cur && cur.provider === PROVIDER && baseName(cur.id) === baseName(m.id) ? "▶ " : "  ";
        const note = !hasRealWindow(m.id)
          ? "   (pil --ctx makes a -32k copy)"
          : registered(ctx, m.id)
            ? ""
            : "   (not registered: run `pil " + m.id + "` once)";
        lines.push(`${active}${m.id} — ${windowOf(m.id)} · ${m.inUse}${note}`);
        lines.push(`     ${m.category}: ${m.use}`);
      }
      if (rest.length) lines.push("", `  Not for chat: ${rest.join(", ")}`);
      lines.push("");
      lines.push("Ctrl+8 next · Ctrl+9 previous · Ctrl+0 /local default · /model picks from every model");
      lines.push("For real work in a local model start a lean session: pil <model> (local_bin/pi-local).");
      lines.push(await ollamaStatus());
      ctx.ui.notify(lines.join("\n"), "info");
    },
  });

  pi.registerShortcut("ctrl+8", {
    description: "Next local model",
    handler: async (ctx: any) => cycle(ctx, 1),
  });

  pi.registerShortcut("ctrl+9", {
    description: "Previous local model",
    handler: async (ctx: any) => cycle(ctx, -1),
  });
}
