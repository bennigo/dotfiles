#!/usr/bin/env node
// H-021 (pi-0028): evaluate Pi's EFFECTIVE permission policy for the KI write boundary with the real installed
// pi-permission-system PermissionManager — not raw JSON keys. A later catch-all ("*": "allow" after the denies)
// or a later scope (global-local, project, project-local, agent frontmatter) can shadow a deny; only the real
// last-match-wins resolution says what Pi does.
//
//   node ki-pi-effective.mjs '<json spec>'
//   spec = {"tools": ["mcp__gmail__send_email", ...], "proxy": [{"server":"gmail","tool":"send_email"}, ...],
//           "paths": ["~/.gmail-mcp/probe.json", ...], "projects": ["/abs/project", ...]}
// Prints JSON {ok, failures[], scopes[]} and exits 0 (all deny) / 1 (a target is not deny) / 2 (cannot evaluate).
// Fails closed: if the manager cannot be loaded, the result is 2, never a pass.
// Env: PI_CODING_AGENT_DIR (default ~/.config/pi/agent), PI_PERMISSION_PACKAGE, PI_HOST_ENTRY.
import * as fs from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';
import { createRequire } from 'node:module';

const out = (o, code) => { process.stdout.write(JSON.stringify(o) + '\n'); process.exit(code); };
let spec;
try { spec = JSON.parse(process.argv[2]); } catch (e) { out({ ok: false, error: `bad spec: ${e.message}` }, 2); }

const agentDir = process.env.PI_CODING_AGENT_DIR || path.join(os.homedir(), '.config/pi/agent');
let PermissionManager, getPathPolicyValues, posixPathFlavor;
try {
  const installed = process.env.PI_PERMISSION_PACKAGE || path.join(agentDir, 'npm/node_modules/@gotgenes/pi-permission-system');
  const hostEntry = process.env.PI_HOST_ENTRY || path.join(agentDir, 'install/releases',
    fs.readFileSync(path.join(agentDir, 'install/current-version'), 'utf8').trim(),
    'node_modules/@earendil-works/pi-coding-agent/dist/index.js');
  const { createJiti } = createRequire(path.join(agentDir, 'npm/package.json'))('jiti');
  const jiti = createJiti(import.meta.url, { interopDefault: true, alias: { '@earendil-works/pi-coding-agent': hostEntry } });
  ({ PermissionManager } = await jiti.import(path.join(installed, 'src/policy/permission-manager.ts')));
  ({ getPathPolicyValues } = await jiti.import(path.join(installed, 'src/access-intent/path-normalization.ts')));
  ({ posixPathFlavor } = await jiti.import(path.join(installed, 'src/path/path-flavor.ts')));
} catch (e) {
  out({ ok: false, error: `cannot load pi-permission-system: ${e.message}` }, 2);
}

// Agent frontmatter scopes: every global agent, and every project agent under the evaluated projects.
const agentNames = (dir) => { try { return fs.readdirSync(dir).filter((f) => f.endsWith('.md')).map((f) => f.slice(0, -3)); } catch { return []; } };
const failures = [];
const scopes = [];
const contexts = [{ cwd: undefined, agents: agentNames(path.join(agentDir, 'agents')) }];
for (const p of spec.projects || []) {
  contexts.push({ cwd: p, agents: [...new Set([...agentNames(path.join(agentDir, 'agents')), ...agentNames(path.join(p, '.pi', 'agents'))])] });
}
for (const ctx of contexts) {
  const manager = new PermissionManager({ agentDir });
  manager.configureForCwd(ctx.cwd ?? null);
  for (const agent of [undefined, ...ctx.agents]) {
    const where = `${ctx.cwd ? ctx.cwd.replace(os.homedir(), '~') : 'global'}${agent ? ` agent:${agent}` : ''}`;
    scopes.push(where);
    const check = (surface, input) => manager.check({ kind: 'tool', surface, input, agentName: agent }).state;
    for (const t of spec.tools || []) {
      const s = check(t, {});
      if (s !== 'deny') failures.push(`${where}: ${t} → ${s}`);
    }
    for (const pr of spec.proxy || []) {
      for (const input of [{ server: pr.server, tool: pr.tool }, { tool: `${pr.server}:${pr.tool}` }, { tool: `${pr.server}_${pr.tool}` }]) {
        const s = check('mcp', input);
        if (s !== 'deny') failures.push(`${where}: proxy ${JSON.stringify(input)} → ${s}`);
      }
    }
    for (const p of spec.paths || []) {
      const values = getPathPolicyValues(p, { cwd: ctx.cwd || os.homedir() }, posixPathFlavor);
      for (const surface of ['path_read', 'path_write']) {
        const s = manager.check({ kind: 'path-values', surface, values, agentName: agent }).state;
        if (s !== 'deny') failures.push(`${where}: ${surface} ${p} → ${s}`);
      }
    }
  }
}
out({ ok: failures.length === 0, failures, scopes }, failures.length ? 1 : 0);
