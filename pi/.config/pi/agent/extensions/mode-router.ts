/**
 * Mode Router — automatic online / offline / private model routing.
 *
 * Three modes:
 *   online   (default) — cloud models available; your normal model choice stands.
 *   offline  (auto)    — cloud unreachable; by default the cloud model is KEPT and
 *                        a one-line notice is shown (auto-switch to a local Ollama
 *                        model is opt-in via AUTO_SWITCH_ON_OFFLINE).
 *   private  (manual)  — `/private` keeps the main model local for this session, also
 *                        after /reload and resume. With no local model active, prompts
 *                        are blocked, not sent to the cloud. Branch summaries are off.
 *                        Tools (web, bash), subagents, other extensions and pi's bug
 *                        report are NOT covered. `/private off` releases it.
 *
 * Design notes:
 *   - Connectivity is probed with a short timeout and cached for CHECK_TTL_MS so we
 *     don't add latency to every prompt.
 *   - We only ever restore a CLOUD model we ourselves saved. If you manually pick a
 *     model (via /model or Ctrl+P) we record it and stop fighting you.
 *   - Local target is the fastest confirmed tool-caller on this GPU (benchmarked):
 *     llama3.1:8b. Fallbacks: qwen3.5, qwen3:8b. NOT qwen2.5-coder / ornith /
 *     deepseek-coder-v2 — those cannot emit tool calls through Ollama's OpenAI API.
 *
 * Commands:
 *   /private        — toggle private (on-device) mode
 *   /online         — force online mode (disable private, restore cloud model)
 *   /mode           — show current mode, connectivity, and active model
 */

import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

// ---- Configuration -------------------------------------------------------

const LOCAL_PROVIDER = "ollama";
// Ordered by preference: the first one found in the registry wins. Only models with an
// entry in models.json and a real window belong here: pi keeps a 4096-token margin
// inside the declared window, so a 4096 entry gets a one-token reply, and a model
// without an entry is assumed to have exactly that. `pil --list` shows which qualify.
const LOCAL_MODELS = ["qwen3.5-32k:latest", "nemotron-3.5-bolt-e4b-32k:latest", "llama3.1-8k:latest"];

// Endpoints used purely as reachability probes (HEAD-ish GET, no auth, no data).
const PROBE_URLS = [
  "https://api.github.com/",
  "https://api.deepseek.com/",
];
const OLLAMA_URL = "http://localhost:11434/api/tags";

const PROBE_TIMEOUT_MS = 5000;
const CHECK_TTL_MS = 30_000; // re-probe connectivity at most every 30s

// Auto-switch to a local Ollama model when connectivity drops?
//   false (default) — stay on the cloud model and only notify; a single
//                     transient VPN/DNS blip was silently swapping the model
//                     mid-session, which is what this flag stops.
//   true            — legacy behaviour: switch offline → local, restore online.
const AUTO_SWITCH_ON_OFFLINE = false;

// Session entry that remembers private mode across /reload and resume (never sent to a model).
const PRIVATE_ENTRY = "mode-router-private";

// ---- State ---------------------------------------------------------------

type Mode = "online" | "offline" | "private";

let privateMode = false;
// True once a private request was about to go to a local model (not proof it arrived) and no
// cloud model was selected since.
let localConfirmed = false;
// The cloud model we switched away from (to restore when back online).
let savedCloudModel: { provider: string; id: string } | null = null;
// True while WE are calling setModel, so model_select doesn't treat it as manual.
let selfSwitching = false;
// Whether the currently active model is a local one that WE forced.
let forcedLocal = false;
// True when the user manually picked a local model — we respect that and
// won't auto-restore cloud over it.
let manualLocal = false;

let lastProbeAt = 0;
let lastOnline = true;
// Whether we've already notified the user about being offline this outage
// (so we don't spam a notice before every prompt while offline).
let offlineNotified = false;

// ---- Helpers -------------------------------------------------------------

async function reachable(url: string): Promise<boolean> {
  try {
    const controller = new AbortController();
    const t = setTimeout(() => controller.abort(), PROBE_TIMEOUT_MS);
    await fetch(url, { method: "GET", signal: controller.signal, cache: "no-store" });
    clearTimeout(t);
    return true; // any HTTP response (even 401/403) means the network is up
  } catch {
    return false;
  }
}

async function isOnline(force = false): Promise<boolean> {
  const now = Date.now();
  if (!force && now - lastProbeAt < CHECK_TTL_MS) return lastOnline;
  lastProbeAt = now;
  for (const url of PROBE_URLS) {
    if (await reachable(url)) {
      lastOnline = true;
      return true;
    }
  }
  lastOnline = false;
  return false;
}

async function ollamaUp(): Promise<boolean> {
  return reachable(OLLAMA_URL);
}

function isLocalModel(m: { provider: string } | null | undefined): boolean {
  return !!m && m.provider === LOCAL_PROVIDER;
}

// Resolve the first local model that both exists in the registry AND is installed.
function findLocalModel(ctx: any) {
  for (const id of LOCAL_MODELS) {
    const m = ctx.modelRegistry?.find?.(LOCAL_PROVIDER, id);
    if (m) return m;
  }
  return null;
}

// Cloud models to restore when online and stuck on a local one (first
// registered wins). Mirrors settings.json's default (GPT-6.1 Sol, OpenAI
// company subscription = $0 marginal within quota), falling through to the
// independent $0 GLM pool and then cheap DeepSeek Flash — so a single
// exhausted quota does not leave the session with no cloud target.
const CLOUD_RESTORE = [
  { provider: "openai-codex", id: "gpt-6.1-sol" },
  { provider: "zai", id: "glm-5.3" },
  { provider: "deepseek", id: "deepseek-flash" },
];

function findCloudModel(ctx: any) {
  for (const m of CLOUD_RESTORE) {
    const found = ctx.modelRegistry?.find?.(m.provider, m.id);
    if (found) return found;
  }
  return null;
}

async function switchTo(pi: any, _ctx: any, model: any): Promise<boolean> {
  selfSwitching = true;
  try {
    const ok = await pi.setModel(model);
    return ok;
  } finally {
    // release on next tick so the model_select event (if any) is ignored
    setTimeout(() => (selfSwitching = false), 0);
  }
}

function currentModel(ctx: any): { provider: string; id: string } | null {
  const m = ctx.model;
  if (!m) return null;
  return { provider: m.provider, id: m.id };
}

// Did the command line name a model (`--model x`)? Pi applies it before
// session_start and fires no model_select for it.
function cliPassedModel(): boolean {
  const argv: string[] = (globalThis as any).process?.argv ?? [];
  return argv.includes("--model");
}

// Core reconciliation: make the active model match the desired mode.
async function reconcile(pi: any, ctx: any, opts: { announce?: boolean } = {}) {
  const online = privateMode ? true : await isOnline();
  const wantLocal = privateMode || !online;
  const cur = currentModel(ctx);

  if (wantLocal) {
    if (isLocalModel(cur)) return; // already local, nothing to do

    // Offline auto-switch is opt-in. When disabled, leave the cloud model
    // active and only tell the user once per outage — no silent model swap.
    if (!privateMode && !AUTO_SWITCH_ON_OFFLINE) {
      if (opts.announce && !offlineNotified) {
        offlineNotified = true;
        ctx.ui.notify(
          "⚠️ Offline detected — staying on the cloud model (auto-switch is off). Use /private to switch to a local model, or /online to re-check.",
          "warn"
        );
      }
      return;
    }

    const local = findLocalModel(ctx);
    if (!local) {
      if (opts.announce) {
        ctx.ui.notify(
          privateMode
            ? "Private mode on, but no local model is registered/installed. `pil --list` shows what is ready."
            : "Offline detected, but no local model is available. Start Ollama; `pil --list` shows what is ready.",
          "warn"
        );
      }
      return;
    }
    if (!(await ollamaUp())) {
      if (opts.announce) {
        ctx.ui.notify("Ollama is not running — can't switch to a local model. `ollama serve`?", "warn");
      }
      return;
    }
    // remember the cloud model so we can restore it later
    if (cur && !isLocalModel(cur)) savedCloudModel = cur;
    const ok = await switchTo(pi, ctx, local);
    if (ok) {
      forcedLocal = true;
      const reason = privateMode ? "private mode" : "offline";
      ctx.ui.notify(`🔒 ${reason}: switched to local ${local.id}.`, "info");
    }
    return;
  }

  // want cloud (online && not private): if we're on a local model, restore cloud.
  offlineNotified = false;
  if (isLocalModel(cur) && !manualLocal) {
    // Prefer the model we saved when WE switched away; otherwise the configured
    // default cloud model — so a session resumed on a local model (from a
    // pre-fix auto-switch) also comes back to cloud automatically.
    const restore =
      (savedCloudModel && ctx.modelRegistry?.find?.(savedCloudModel.provider, savedCloudModel.id)) ||
      findCloudModel(ctx);
    if (restore) {
      const ok = await switchTo(pi, ctx, restore);
      if (ok) {
        forcedLocal = false;
        ctx.ui.notify(`🌐 online: restored ${restore.id}.`, "info");
        savedCloudModel = null;
      }
    }
  }
}

// Private mode is a promise, so it must hold when something fails: try to get onto a local
// model, and report whether the active model really is one. Never throws, because pi logs an
// error from a hook and then sends the prompt anyway.
async function ensureLocal(pi: any, ctx: any): Promise<boolean> {
  try {
    await reconcile(pi, ctx, { announce: true });
    return isLocalModel(currentModel(ctx));
  } catch {
    return false;
  }
}

function tell(ctx: any, text: string, type: "info" | "warning" | "error") {
  try {
    ctx.ui.notify(text, type);
  } catch {
    // no UI (print mode): blocking matters more than the message
  }
}

function setPrivate(pi: any, on: boolean) {
  privateMode = on;
  localConfirmed = false;
  pi.appendEntry(PRIVATE_ENTRY, { on });
}

function savedPrivate(ctx: any): boolean {
  const entries = (ctx.sessionManager?.getEntries?.() ?? []).filter(
    (e: any) => e.type === "custom" && e.customType === PRIVATE_ENTRY
  );
  return entries.at(-1)?.data?.on === true;
}

function modeName(): Mode {
  if (privateMode) return "private";
  return lastOnline ? "online" : "offline";
}

// ---- Extension -----------------------------------------------------------

export default function (pi: ExtensionAPI) {
  // Initial probe + reconcile on session start (no forced switch noise unless needed).
  pi.on("session_start", async (_event, ctx) => {
    // /reload and resume load this file afresh. Without this, a private session came back
    // on a cloud model with its whole history.
    privateMode = savedPrivate(ctx);
    // A model chosen on the command line is a manual pick too. Pi applies it before
    // this event without firing model_select, so without this reconcile() read it as
    // a local model left over from an old session and "restored" a cloud one over
    // it: `pi --model ollama/…` could never stay local (2026-12-19).
    if (cliPassedModel() && isLocalModel(currentModel(ctx))) {
      manualLocal = true;
      forcedLocal = false;
      savedCloudModel = null;
    }
    await isOnline(true);
    await reconcile(pi, ctx, { announce: false });
  });

  // Private mode without a local model: stop the prompt here, before anything is sent.
  pi.on("input", async (event, ctx) => {
    if (!privateMode || (await ensureLocal(pi, ctx))) return;
    tell(
      ctx,
      "⛔ Not sent: private mode is on but no local model is active. Start Ollama and send again, or `/private off`.",
      "error"
    );
    try {
      if (event.source === "interactive") ctx.ui.setEditorText(event.text); // keep what was typed
    } catch {
      // still blocked
    }
    return { action: "handled" as const };
  });

  // Backstop for requests that no typed prompt starts: a run already going when /private was
  // turned on, or one another extension triggers. Abort it and empty the payload.
  pi.on("before_provider_request", (event, ctx) => {
    if (!privateMode) return;
    try {
      const cur = currentModel(ctx);
      if (cur && isLocalModel(cur) && (event.payload as any)?.model === cur.id) {
        localConfirmed = true;
        return;
      }
      ctx.abort();
    } catch {
      // fall through: the empty payload still carries nothing
    }
    tell(ctx, "⛔ Request stopped: private mode is on and this one was not for a local model.", "error");
    return {};
  });

  // Summaries send the conversation without passing the hook above, and pi picks their model
  // before it asks us (pi-0039). Switching to a local model here is therefore too late: cancel
  // unless the model was already local. localConfirmed also covers a switch made while another
  // extension's handler ran before this one. The next prompt gets back onto a local model.
  const cancelUnlessLocal = (ctx: any) => {
    if (!privateMode) return;
    try {
      if (localConfirmed && isLocalModel(currentModel(ctx))) return;
    } catch {
      // unknown model: cancel
    }
    tell(
      ctx,
      "⛔ Summary cancelled: private mode is on and the model was not confirmed local. Send a prompt first, then try again.",
      "error"
    );
    return { cancel: true };
  };
  pi.on("session_before_compact", async (_event, ctx) => cancelUnlessLocal(ctx));
  pi.on("session_before_tree", async (event, ctx) => {
    if (!privateMode || (event as any).preparation?.userWantsSummary === false) return; // sends nothing
    // Here pi picks the model AFTER this hook, so a switch in between would leak (pi-0040).
    tell(ctx, "⛔ Branch summaries are off in private mode. Navigate without a summary, or `/private off`.", "error");
    return { cancel: true };
  });

  // Re-check before every prompt so the mode tracks reality as it changes.
  pi.on("before_agent_start", async (_event, ctx) => {
    await reconcile(pi, ctx, { announce: true });
  });

  // If the user manually changes model, respect it: stop forcing/restoring.
  pi.on("model_select", async (event, _ctx) => {
    if (!isLocalModel((event as any).model)) localConfirmed = false;
    if (selfSwitching) return; // our own switch — ignore
    // A session RESTORE is not a manual choice — it just replays the model the
    // session happened to end on (which, for pre-fix sessions, was a local
    // one). Treating it as manual would set manualLocal and permanently block
    // the cloud restore below — exactly the "still switching / stuck on local"
    // bug. So ignore restore; only genuine user picks (set/cycle) count.
    if ((event as any).source === "restore") return;
    // A genuine manual selection: adopt it as the baseline.
    forcedLocal = false;
    const m = (event as any).model;
    if (m) {
      if (m.provider === LOCAL_PROVIDER) {
        manualLocal = true; // user chose local — respect it
        savedCloudModel = null;
      } else {
        manualLocal = false;
        savedCloudModel = { provider: m.provider, id: m.id };
      }
    }
  });

  pi.registerCommand("private", {
    description: "Toggle private mode: local main model only, prompts are blocked without one",
    handler: async (args, ctx) => {
      const arg = (args ?? "").trim().toLowerCase();
      if (arg === "off" || arg === "0" || arg === "false") {
        setPrivate(pi, false);
      } else if (arg === "on" || arg === "1" || arg === "true") {
        setPrivate(pi, true);
      } else if (arg === "") {
        setPrivate(pi, !privateMode); // bare /private toggles
      } else {
        // A typo must not release private mode.
        tell(ctx, `Unknown: /private ${arg}. Use on or off; /mode shows the state. Nothing changed.`, "warning");
        return;
      }
      if (!privateMode) {
        await reconcile(pi, ctx, { announce: true });
        tell(
          ctx,
          "🌐 Private mode OFF. A cloud model gets this session's earlier messages too; use /new to leave them behind.",
          "info"
        );
        return;
      }
      // Say "ON" only once a local model is active.
      if (await ensureLocal(pi, ctx)) {
        tell(
          ctx,
          `🔒 Private mode ON for this session: main model is ollama/${currentModel(ctx)?.id}. Tools, subagents and other extensions are not isolated.`,
          "info"
        );
      } else {
        tell(
          ctx,
          "⛔ Private mode NOT ready: no local model is active. Prompts are blocked until one is, or until `/private off`.",
          "error"
        );
      }
    },
  });

  pi.registerCommand("online", {
    description: "Force online mode: disable private mode and restore the cloud model",
    handler: async (_args, ctx) => {
      setPrivate(pi, false);
      await isOnline(true);
      await reconcile(pi, ctx, { announce: true });
      ctx.ui.notify("🌐 Online mode.", "info");
    },
  });

  pi.registerCommand("mode", {
    description: "Show current routing mode, connectivity, and active model",
    handler: async (_args, ctx) => {
      const online = await isOnline(true);
      const cur = currentModel(ctx);
      const lines = [
        "## Mode Router",
        `  Mode:         ${modeName().toUpperCase()}`,
        `  Private:      ${!privateMode ? "off" : isLocalModel(cur) ? "ON" : "ON, BLOCKING (no local model active)"}`,
        `  Connectivity: ${online ? "online" : "OFFLINE"}`,
        `  Ollama:       ${(await ollamaUp()) ? "running" : "not running"}`,
        `  Active model: ${cur ? `${cur.provider}/${cur.id}` : "unknown"}`,
        `  Forced local: ${forcedLocal ? "yes (by mode-router)" : "no"}`,
        `  Auto-switch:  ${AUTO_SWITCH_ON_OFFLINE ? "on" : "off (stays on cloud)"}`,
        `  Saved cloud:  ${savedCloudModel ? `${savedCloudModel.provider}/${savedCloudModel.id}` : "none"}`,
        "",
        "  /private   toggle private mode (local main model)",
        "  /online    restore cloud model",
      ];
      ctx.ui.notify(lines.join("\n"), "info");
    },
  });
}
