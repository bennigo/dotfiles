#!/usr/bin/env -S npx tsx
/**
 * bgo-toolkit: Memory bridge between Pi and Claude Code.
 *
 * Reads/writes ~/.claude/projects/<encoded-cwd>/memory/ tree.
 * Append-only writes, shared read pool. Both agents read from the same files.
 *
 * Claude Code auto-loads memory from this directory. Pi reads via this extension.
 * When Pi writes, it follows the same format Claude Code uses (markdown + frontmatter).
 */

import * as fs from "node:fs";
import * as path from "node:path";
import { spawn } from "node:child_process";
import type { AgentToolResult, ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

const MEMORY_BASE = path.join(process.env.HOME || "/home/bgo", ".claude", "projects");

function encodeCwd(cwd: string): string {
  // Claude Code encodes the cwd by replacing EVERY non-alphanumeric character
  // with "-" (one dash per char, no collapsing): "/home/bgo/.dotfiles" →
  // "-home-bgo--dotfiles". Earlier versions here replaced only "/" (and
  // memory.sh replaced only "/" and "."), so paths containing "." or "_" landed
  // in different trees per harness — three encoding families coexisted
  // ("-home-bgo--dotfiles" vs "-home-bgo-.dotfiles" vs legacy "home-bgo-*").
  // Match Claude Code exactly so both agents share one tree per project.
  // NOTE: pre-fix trees still exist and need a one-time merge (assessment P1).
  return cwd.replace(/[^a-zA-Z0-9]/g, "-");
}

function getMemoryDir(cwd: string): string {
  return path.join(MEMORY_BASE, encodeCwd(cwd), "memory");
}

function listMemories(cwd: string): { name: string; description: string; path: string }[] {
  const dir = getMemoryDir(cwd);
  if (!fs.existsSync(dir)) return [];

  return fs.readdirSync(dir)
    // H-015: MEMORY*.md indexes/chapters are structure, not recallable entries (even with frontmatter).
    .filter((f) => f.endsWith(".md") && !f.startsWith("MEMORY"))
    .map((f) => {
      const filepath = path.join(dir, f);
      const content = fs.readFileSync(filepath, "utf-8");
      const nameMatch = content.match(/^---\nname:\s*(.+)$/m);
      const descMatch = content.match(/^description:\s*(.+)$/m);
      return {
        name: nameMatch?.[1] || f.replace(".md", ""),
        description: descMatch?.[1] || "",
        path: filepath,
      };
    });
}

// Sorted insert into a MEMORY.md index. Entries are the `- [Title](file.md) — …` lines; the new
// line goes before the first entry whose title sorts after it, after the last entry when there
// is none, and at the end of the file when there are no entries yet. Every other line keeps its
// place. Exported for tests.
export function insertIndexLine(indexText: string, line: string): string {
  const title = (l: string) => (l.match(/^- \[(.*?)\]/)?.[1] ?? "").toLowerCase();
  const cmp = (a: string, b: string) =>
    a.localeCompare(b, "en", { numeric: true, sensitivity: "base" });
  const lines = indexText.split("\n");
  const entries = lines.map((l, i) => ({ l, i })).filter((e) => e.l.startsWith("- ["));
  if (entries.length === 0) {
    return indexText === "" || indexText.endsWith("\n") ? `${indexText}${line}\n` : `${indexText}\n${line}\n`;
  }
  const newTitle = title(line);
  const after = entries.find((e) => cmp(title(e.l), newTitle) > 0);
  const at = after ? after.i : entries[entries.length - 1].i + 1;
  lines.splice(at, 0, line);
  const joined = lines.join("\n");
  return joined.endsWith("\n") ? joined : `${joined}\n`;
}

// ── H-006: safe writer — lock, no silent overwrite, MEMORY.md index line, strict C5 schema ──

const MEMORY_TYPES = ["user", "feedback", "project", "reference"] as const;
type MemoryType = (typeof MEMORY_TYPES)[number];

const LOCK_TIMEOUT_MS = 5_000;

async function withMemoryLock<T>(dir: string, fn: () => T | Promise<T>): Promise<T> {
  const lockPath = path.join(dir, ".lock");
  // H-020: share memory.sh's advisory flock on a persistent inode. Never unlink it:
  // file age/existence says nothing about a held flock. No native npm dependency.
  // --no-fork execs the holder directly, so EOF (including parent death) or a kill
  // releases the OS lock without leaving a grandchild holding the descriptor.
  const child = spawn("flock", [
    "--exclusive", "--timeout", String(LOCK_TIMEOUT_MS / 1000),
    "--conflict-exit-code", "75", "--no-fork", lockPath,
    process.execPath, "-e", 'process.stdout.write("locked\\n"); process.stdin.resume();',
  ], { stdio: ["pipe", "pipe", "ignore"] });

  let releasing = false;
  let rejectReady!: (error: Error) => void;
  let rejectLost!: (error: Error) => void;
  const lost = new Promise<never>((_resolve, reject) => { rejectLost = reject; });
  // An early exit can precede the acquisition await; attach a handler immediately.
  void lost.catch(() => {});
  const ready = new Promise<void>((resolve, reject) => {
    rejectReady = reject;
    let output = "";
    child.stdout.setEncoding("utf8").on("data", (data: string) => {
      output += data;
      if (output === "locked\n") resolve();
      else if (output.includes("\n") || output.length > 32) {
        reject(new Error("memory-bridge: invalid flock readiness response"));
      }
    });
    child.once("error", () => reject(new Error("memory-bridge: cannot start flock")));
    // EPIPE on a failed acquisition must not become an unhandled stream error.
    child.stdin.on("error", () => {});
  });
  const closed = new Promise<void>((resolve) => {
    child.once("close", (code, signal) => {
      if (!releasing) {
        const error = new Error(code === 75
          ? `memory-bridge: timed out after ${LOCK_TIMEOUT_MS}ms waiting for ${lockPath}`
          : `memory-bridge: flock holder exited (code ${code}, signal ${signal})`);
        rejectReady(error);
        rejectLost(error);
      }
      resolve();
    });
  });
  // Also bound helper startup (e.g. an executable that never sends readiness).
  const startupTimer = setTimeout(() => {
    rejectReady(new Error("memory-bridge: timed out starting flock holder"));
  }, LOCK_TIMEOUT_MS + 2000);
  try {
    await ready;
    clearTimeout(startupTimer);
    return await Promise.race([Promise.resolve().then(fn), lost]);
  } finally {
    releasing = true;
    clearTimeout(startupTimer);
    child.stdin.end();
    const killTimer = setTimeout(() => { child.kill("SIGKILL"); }, 1000);
    try { await closed; } finally { clearTimeout(killTimer); }
  }
}

function slugifyFirstLine(firstLine: string): string {
  const slug = firstLine
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 50)
    .replace(/-+$/g, "");
  return slug || `memory-${Date.now()}`;
}

interface SaveResult {
  filepath: string;
  slug: string;
  indexLines: number;
  indexCreated: boolean;
}

async function saveMemory(cwd: string, text: string, type: MemoryType = "project"): Promise<SaveResult> {
  const dir = getMemoryDir(cwd);
  fs.mkdirSync(dir, { recursive: true });

  const firstLine = text.split("\n")[0].slice(0, 80).trim();
  const desc = text.replace(/\s+/g, " ").trim().slice(0, 100);
  const slug = slugifyFirstLine(firstLine);
  const filepath = path.join(dir, `${slug}.md`);
  const index = path.join(dir, "MEMORY.md");

  return withMemoryLock(dir, () => {
    // C6: never silently overwrite an existing entry
    if (fs.existsSync(filepath)) {
      throw new Error(
        `entry already exists: ${slug}.md — memory_save never overwrites. Reword the title (first line) or remove the old entry first.`,
      );
    }

    // C5: strict writer frontmatter (same schema memory.sh emits)
    const frontmatter = [
      "---",
      `name: ${slug}`,
      `description: ${desc}`,
      "metadata:",
      `  type: ${type}`,
      "---",
      "",
    ].join("\n");
    fs.writeFileSync(filepath, `${frontmatter}${text}\n`, "utf-8");

    // C3: every entry is indexed from MEMORY.md. The line is inserted in sorted position among
    // the entries, not appended: two machines write this file, and git merges inserts at
    // different places cleanly while two appends at the end conflict and stop the vault sync
    // (holuhraun, 2027-01-01).
    let indexCreated = false;
    if (!fs.existsSync(index)) {
      fs.writeFileSync(index, "# Project Memory\n\n", "utf-8");
      indexCreated = true;
    }
    const linkTitle = firstLine.replace(/[[\]]/g, "").slice(0, 80);
    const indexText = insertIndexLine(
      fs.readFileSync(index, "utf-8"),
      `- [${linkTitle}](${slug}.md) — ${desc}`,
    );
    fs.writeFileSync(index, indexText, "utf-8");
    const indexLines = indexText.split("\n").length;

    return { filepath, slug, indexLines, indexCreated };
  });
}

export default function (pi: ExtensionAPI) {
  let projectCwd = "";

  pi.on("session_start", async (_event, ctx) => {
    projectCwd = ctx.cwd;
    const memories = listMemories(projectCwd);
    if (memories.length > 0) {
      ctx.ui.notify(`📦 memory-bridge: ${memories.length} memory(s) for this project`, "info");
    } else {
      ctx.ui.notify("📦 memory-bridge: ready (no memories yet)", "info");
    }
  });

  // ── memory_recall tool ────────────────────────────────────────

  pi.registerTool({
    name: "memory_recall",
    label: "Recall Memory",
    description: "Recall saved project memories from the shared Pi/Claude Code memory tree. Use at the start of a session to load context from previous sessions.",
    promptSnippet: "Recall project memories shared with Claude Code",
    promptGuidelines: [
      "Use memory_recall at the start of a session to load context from previous work in this project.",
      "Memories are shared between Pi and Claude Code — both agents read/write the same files.",
    ],
    parameters: Type.Object({
      filter: Type.Optional(Type.String({ description: "Optional text filter for memory names/descriptions" })),
    }),

    async execute(_toolCallId, params) {
      const memories = listMemories(projectCwd);

      let filtered = memories;
      if (params.filter) {
        const f = params.filter.toLowerCase();
        filtered = memories.filter(
          (m) => m.name.toLowerCase().includes(f) || m.description.toLowerCase().includes(f),
        );
      }

      if (memories.length === 0) {
        return {
          content: [{ type: "text", text: "No saved memories for this project." }],
          details: { count: 0, total: 0 },
        };
      }

      const loaded = filtered.map((m) => {
        const content = fs.readFileSync(m.path, "utf-8");
        // Strip frontmatter for display
        const body = content.replace(/^---[\s\S]*?---\n*/, "").trim();
        return `### ${m.name}\n${m.description ? `*${m.description}*\n\n` : ""}${body.slice(0, 500)}${body.length > 500 ? "..." : ""}`;
      });

      const note = filtered.length < memories.length
        ? `\n*(showing ${filtered.length} of ${memories.length} memories)*`
        : "";

      return {
        content: [
          {
            type: "text",
            text: `## Project Memories (${filtered.length})\n\n${loaded.join("\n\n---\n\n")}${note}`,
          },
        ],
        details: { count: filtered.length, total: memories.length },
      };
    },
  });

  // ── memory_save tool ──────────────────────────────────────────

  pi.registerTool({
    name: "memory_save",
    label: "Save Memory",
    description: "Save a project memory to the shared Pi/Claude Code memory tree. Both agents will see it. Use to persist important decisions, patterns, or context across sessions.",
    promptSnippet: "Save project memory (shared with Claude Code)",
    promptGuidelines: [
      "Use memory_save to persist important discoveries, decisions, or patterns for future sessions.",
      "Memories are shared with Claude Code — both agents can read them.",
      "Write concise, specific memories. First line is used as the title.",
      "memory_save never overwrites: a same-title entry errors — reword the title or remove the old one first.",
    ],
    parameters: Type.Object({
      text: Type.String({ description: "Memory content (first line becomes title)" }),
      type: Type.Optional(
        Type.String({ description: "Memory type: user | feedback | project | reference (default: project)" }),
      ),
    }),

    async execute(_toolCallId, params): Promise<AgentToolResult<{ filepath?: string; indexLines?: number; type?: MemoryType }>> {
      try {
        const type = (MEMORY_TYPES as readonly string[]).includes(params.type ?? "")
          ? (params.type as MemoryType)
          : "project";
        const result = await saveMemory(projectCwd, params.text, type);
        const warn =
          result.indexLines > 180
            ? ` ⚠ MEMORY.md is ${result.indexLines} lines (loads max 200 lines/25KB) — split into topic files`
            : "";
        return {
          content: [
            {
              type: "text",
              text: `Memory saved: ${result.slug}.md (type: ${type}, indexed in MEMORY.md${result.indexCreated ? ", index created" : ""})${warn}`,
            },
          ],
          details: { filepath: result.filepath, indexLines: result.indexLines, type },
        };
      } catch (err: any) {
        return {
          content: [{ type: "text", text: `Failed: ${err.message}` }],
          isError: true,
          details: {},
        };
      }
    },
  });
}
