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
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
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
    .filter((f) => f.endsWith(".md"))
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

// ── H-006: safe writer — lock, no silent overwrite, MEMORY.md index line, strict C5 schema ──

const MEMORY_TYPES = ["user", "feedback", "project", "reference"] as const;
type MemoryType = (typeof MEMORY_TYPES)[number];

const LOCK_TIMEOUT_MS = 5_000;
const STALE_LOCK_MS = 30_000;

async function withMemoryLock<T>(dir: string, fn: () => T | Promise<T>): Promise<T> {
  const lockPath = path.join(dir, ".lock");
  const deadline = Date.now() + LOCK_TIMEOUT_MS;
  for (;;) {
    let fd: number;
    try {
      // H-018: openSync takes flags as a string; an options object throws ERR_INVALID_ARG_VALUE
      fd = fs.openSync(lockPath, "wx"); // exclusive create
    } catch (err: any) {
      if (err.code !== "EEXIST") throw err;
      // Lock exists: break it if stale (crashed writer), else wait and retry.
      let stale = false;
      try {
        const st = fs.statSync(lockPath);
        stale = Date.now() - st.mtimeMs > STALE_LOCK_MS;
      } catch { /* lock vanished; retry */ }
      if (stale) {
        try { fs.unlinkSync(lockPath); } catch { /* raced; retry */ }
        continue;
      }
      if (Date.now() > deadline) {
        throw new Error(`memory-bridge: timed out after ${LOCK_TIMEOUT_MS}ms waiting for ${lockPath}`);
      }
      await new Promise((r) => setTimeout(r, 50));
      continue;
    }
    try {
      return await fn();
    } finally {
      try { fs.closeSync(fd); } catch { /* ignore */ }
      try { fs.unlinkSync(lockPath); } catch { /* ignore */ }
    }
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

    // C3: every entry is indexed from MEMORY.md
    let indexCreated = false;
    if (!fs.existsSync(index)) {
      fs.writeFileSync(index, "# Project Memory\n\n", "utf-8");
      indexCreated = true;
    }
    const linkTitle = firstLine.replace(/[[\]]/g, "").slice(0, 80);
    fs.appendFileSync(index, `- [${linkTitle}](${slug}.md) — ${desc}\n`, "utf-8");
    const indexLines = fs.readFileSync(index, "utf-8").split("\n").length;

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
          details: { count: 0 },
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

    async execute(_toolCallId, params) {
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
