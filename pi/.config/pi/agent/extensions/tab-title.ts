/**
 * Tab Title — put the conversation topic in the terminal title.
 *
 * pi's own title is only "π - <cwd>", which says nothing a herdr tab doesn't
 * already show. Claude Code titles its terminal with the conversation topic,
 * and herdr-tab-namer (local_bin) turns that into tab labels like
 * "2. claude·Neovim uppsetning…". This gives pi tabs the same: "3. pi·<topic>".
 *
 * Topic, in order of preference:
 *   1. the session name (/name, --name, pi.setSessionName) — set it when the
 *      first prompt is a poor description of the work
 *   2. the first user prompt of the session (first line, ~48 chars)
 *   3. nothing → plain "π - <cwd>" (herdr-tab-namer then shows just "pi")
 *
 * Title format stays "π - <topic>" so pi's convention is kept and the namer
 * can strip the "π - " prefix.
 */

import path from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";

const MAX = 48;

function textOf(content: unknown): string {
	if (typeof content === "string") return content;
	if (Array.isArray(content)) {
		return content
			.map((p: any) => (p && p.type === "text" && typeof p.text === "string" ? p.text : ""))
			.join(" ");
	}
	return "";
}

function shorten(s: string): string {
	const line = s.replace(/\s+/g, " ").trim();
	// Slash commands / skill invocations are not topics.
	if (!line || line.startsWith("/")) return "";
	return line.length > MAX ? `${line.slice(0, MAX - 1).trimEnd()}…` : line;
}

function firstPrompt(ctx: ExtensionContext): string {
	try {
		for (const e of ctx.sessionManager.getBranch() as any[]) {
			if (e?.type === "message" && e.message?.role === "user") {
				const t = shorten(textOf(e.message.content));
				if (t) return t;
			}
		}
	} catch {
		// no session (print mode, ephemeral) — fall through
	}
	return "";
}

export default function (pi: ExtensionAPI) {
	let topic = "";

	function apply(ctx: ExtensionContext) {
		if (!ctx.hasUI) return;
		const name = pi.getSessionName();
		const t = (name && shorten(name)) || topic;
		ctx.ui.setTitle(t ? `π - ${t}` : `π - ${path.basename(process.cwd())}`);
	}

	pi.on("session_start", async (_event, ctx) => {
		topic = firstPrompt(ctx); // resume/fork: recover the topic from history
		apply(ctx);
	});

	pi.on("input", async (event, ctx) => {
		if (!topic && event.source !== "extension") {
			topic = shorten(event.text ?? "");
			if (topic) apply(ctx);
		}
		return undefined;
	});

	pi.on("session_info_changed", async (_event, ctx) => apply(ctx));
	// Re-assert after a run in case anything else retitled the terminal.
	pi.on("agent_settled", async (_event, ctx) => apply(ctx));
}
