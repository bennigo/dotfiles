/**
 * Subagent guards: load the parent's guard extensions in every local subagent.
 *
 * Foreground children (`async: false`) load none of the parent's extensions, so the permission rules did not apply to
 * them (pi-0041). pi-subagents can require extensions in every child, and refuses to start one that cannot load them:
 * "Keep a guard in every child" in its docs/agents.md. Only one registration per session is allowed, so every guard
 * belongs in GUARDS. Children on external CLI runners or other machines cannot load these.
 *
 * Test: harness/test-subagent-guards.mjs
 */
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { type ExtensionAPI, getAgentDir } from "@earendil-works/pi-coding-agent";

const modules = join(getAgentDir(), "npm", "node_modules");

/** The extension file a pi package declares. */
function entry(pkg: string): string {
  const dir = join(modules, pkg);
  const files = JSON.parse(readFileSync(join(dir, "package.json"), "utf8")).pi?.extensions;
  if (files?.length !== 1) throw new Error(`${pkg}: expected one extension file, found ${files?.length ?? 0}`);
  return join(dir, files[0]);
}

const GUARDS: { id: string; path: () => string }[] = [
  { id: "permission-system", path: () => entry("@gotgenes/pi-permission-system") },
  { id: "safety-net", path: () => entry("cc-safety-net") },
  { id: "protected-paths", path: () => join(getAgentDir(), "extensions", "bgo-toolkit", "protected-paths.ts") },
];

const LAUNCHES = new Set(["subagent", "subagent_workflow", "subagent_resume"]);

export default function (pi: ExtensionAPI) {
  let registration: { dispose(): void } | undefined;
  let failure: string | undefined = "Subagent guards are not registered yet.";

  pi.on("session_start", async (_event, ctx) => {
    try {
      const api = createRequire(join(modules, "pi-subagents", "package.json")).resolve(
        "pi-subagents/required-child-extensions"
      );
      const { registerRequiredChildExtensions } = await import(pathToFileURL(api).href);
      registration?.dispose(); // pi can send session_start twice for one session
      registration = registerRequiredChildExtensions({
        sessionId: ctx.sessionManager.getSessionId(),
        extensions: GUARDS.map((g) => ({ id: g.id, path: g.path() })),
      });
      failure = undefined;
    } catch (error) {
      failure = `Subagents are blocked: their guards could not be registered (${(error as Error).message}). Fix extensions/subagent-guards.ts, then /reload.`;
      throw error; // pi shows it at startup
    }
  });

  // Better no subagent than one without guards.
  pi.on("tool_call", (event) =>
    failure && LAUNCHES.has(event.toolName) ? { block: true, reason: failure } : undefined
  );
  pi.on("session_shutdown", () => registration?.dispose());
}
