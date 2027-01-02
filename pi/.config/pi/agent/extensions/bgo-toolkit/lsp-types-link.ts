#!/usr/bin/env -S npx tsx
/**
 * bgo-toolkit: keep a version-independent pointer to pi's current release.
 *
 * tsconfig.json points the TypeScript language server at
 * ~/.config/pi/agent/.bgo-lsp-release/node_modules (→ the current release) so
 * it resolves the exact same packages the runtime uses: the host provides
 * typebox, its own SDK types and @types/node, and this package deliberately
 * declares no dependencies. The release directory is version-specific and
 * `pi update` changes it, so this extension re-aims that one symlink at the
 * current release on every session start. Idempotent; touches nothing else;
 * silent unless something fails. Without a managed install it does nothing.
 *
 * The link targets the release directory, not its node_modules: the host
 * packages' own .d.ts files import their dependencies (provider SDKs, …) as
 * bare specifiers, which resolve by walking up to the release's node_modules.
 * A link straight at node_modules breaks that walk-up (2026-01-01: 751 of
 * 1503 declaration files unresolved, and every schema static type became
 * `unknown`).
 */

import { existsSync, readFileSync, readlinkSync, renameSync, symlinkSync, unlinkSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const AGENT_DIR = process.env.PI_CODING_AGENT_DIR || join(homedir(), ".config", "pi", "agent");
const INSTALL_ROOT = process.env.PI_MANAGED_INSTALL_ROOT || join(AGENT_DIR, "install");
const LINK = join(AGENT_DIR, ".bgo-lsp-release");

function linkIsCurrent(target: string): boolean {
  try {
    return readlinkSync(LINK) === target;
  } catch {
    return false;
  }
}

/** Point LINK at the current managed release directory. Returns null, or a failure message. */
function refreshTypesLink(): string | null {
  const versionFile = join(INSTALL_ROOT, "current-version");
  if (!existsSync(versionFile)) return null; // not a managed install → nothing to do
  const version = readFileSync(versionFile, "utf8").trim();
  const target = join(INSTALL_ROOT, "releases", version);
  if (!existsSync(join(target, "node_modules"))) return `release ${version} has no node_modules at ${target}`;
  if (linkIsCurrent(target)) return null;
  const staged = `${LINK}.tmp-${process.pid}`;
  try {
    symlinkSync(target, staged);
    renameSync(staged, LINK); // atomic replace, whether or not LINK already exists
    return null;
  } catch (err) {
    try {
      unlinkSync(staged);
    } catch {
      // nothing was staged
    }
    return `could not point ${LINK} at the current release: ${(err as Error).message}`;
  }
}

export default function (pi: ExtensionAPI) {
  pi.on("session_start", async (_event, ctx) => {
    const problem = refreshTypesLink();
    if (problem) ctx.ui.notify(`LSP types link: ${problem}`, "warning");
  });
}
