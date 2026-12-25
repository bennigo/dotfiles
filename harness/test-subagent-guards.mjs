#!/usr/bin/env node
// pi-0041: guard extensions must also apply in foreground subagents.
// Runs the installed pi with the installed packages, in a temporary HOME, against a scripted model on localhost.
// The tool calls are harmless even when nothing blocks them. No real provider, key or config is used.
// Run: node --test harness/test-subagent-guards.mjs    (GUARDS_TS selects another file)
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import * as fs from 'node:fs';
import * as http from 'node:http';
import * as os from 'node:os';
import * as path from 'node:path';
import { fileURLToPath } from 'node:url';
import { test } from 'node:test';

const root = path.dirname(fileURLToPath(import.meta.url));
const real = process.env.PI_CODING_AGENT_DIR || path.join(os.homedir(), '.config/pi/agent');
const ext = process.env.GUARDS_TS || path.join(root, '../pi/.config/pi/agent/extensions/subagent-guards.ts');
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const CALLS = [
  ['bash', { command: 'ls -ld -- ./pi-probe-nonexistent.pem' }],
  ['bash', { command: 'git reset --hard' }], // the temp cwd is not a repository
  ['write', { path: 'node_modules/probe.txt', content: 'x' }], // only protected-paths covers this

];
const text = (m) => (typeof m?.content === 'string' ? m.content : JSON.stringify(m?.content ?? ''));

async function run({ guards = true, broken = false, async: background = false } = {}) {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'pi-guards-'));
  const agent = path.join(base, 'agent'), cwd = path.join(base, 'cwd');
  fs.mkdirSync(path.join(agent, 'extensions/pi-permission-system'), { recursive: true });
  fs.mkdirSync(path.join(agent, 'agents')); fs.mkdirSync(path.join(agent, 'npm')); fs.mkdirSync(cwd);
  const nm = path.join(agent, 'npm/node_modules');
  fs.symlinkSync(path.join(real, 'npm/node_modules'), nm);
  fs.symlinkSync(path.join(real, 'extensions/bgo-toolkit'), path.join(agent, 'extensions/bgo-toolkit'));
  fs.copyFileSync(path.join(real, 'extensions/pi-permission-system/config.json'), path.join(agent, 'extensions/pi-permission-system/config.json'));
  const extensions = ['pi-subagents', '@gotgenes/pi-permission-system', 'cc-safety-net'].map((p) => path.join(nm, p));
  extensions.push(path.join(agent, 'extensions/bgo-toolkit/protected-paths.ts'));
  if (guards) {
    const file = path.join(agent, 'extensions/subagent-guards.ts');
    const source = fs.readFileSync(ext, 'utf8');
    fs.writeFileSync(file, broken ? source.replace('"protected-paths.ts"', '"missing.ts"') : source);
  }
  fs.writeFileSync(path.join(agent, 'agents/probe.md'), '---\nname: probe\ndescription: test\ntools: bash, write\nmodel: fake/m\n---\nTest.\n');

  const results = { parent: [], child: [], launch: '' };
  const server = http.createServer(async (req, res) => {
    let b = ''; for await (const c of req) b += c;
    const messages = JSON.parse(b || '{}').messages ?? [];
    const last = messages.at(-1), user = text(messages.findLast((m) => m.role === 'user'));
    const who = user.includes('CHILD_TASK') ? 'child' : 'parent';
    let calls = [];
    if (last?.role === 'tool') {
      const out = messages.slice(messages.findLastIndex((m) => m.role === 'assistant') + 1).map(text);
      if (user.includes('LAUNCH')) results.launch = out.join('\n'); else results[who].push(...out);
    } else if (user.includes('LAUNCH')) calls = [['subagent', { agent: 'probe', task: 'CHILD_TASK', async: background }]];
    else if (user.includes('CHILD_TASK') || user.includes('TRY')) calls = CALLS;
    res.writeHead(200, { 'content-type': 'text/event-stream' });
    const send = (delta, finish_reason) => res.write(`data: ${JSON.stringify({ id: '1', object: 'chat.completion.chunk', created: 1, model: 'm', choices: [{ index: 0, delta, finish_reason }] })}\n\n`);
    send(calls.length
      ? { role: 'assistant', tool_calls: calls.map(([name, a], index) => ({ index, id: `c${Date.now()}${index}`, type: 'function', function: { name, arguments: JSON.stringify(a) } })) }
      : { role: 'assistant', content: 'ok' }, null);
    send({}, calls.length ? 'tool_calls' : 'stop'); res.end('data: [DONE]\n\n');
  });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  fs.writeFileSync(path.join(agent, 'models.json'), JSON.stringify({ providers: { fake: {
    baseUrl: `http://127.0.0.1:${server.address().port}/v1`, api: 'openai-completions', apiKey: 'dummy',
    models: [{ id: 'm', name: 'm', reasoning: false, input: ['text'], contextWindow: 200000, maxTokens: 2048, cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 } }],
  } } }));
  fs.writeFileSync(path.join(agent, 'settings.json'), JSON.stringify({ extensions }));
  const env = { PATH: process.env.PATH, HOME: base, PI_CODING_AGENT_DIR: agent, PI_CODING_AGENT_SESSION_DIR: path.join(base, 'sessions'), PI_OFFLINE: '1' };
  const pi = spawn(path.join(os.homedir(), '.local/bin/pi'), ['--mode', 'rpc', '--offline', '-ns', '-np', '-nc', '--no-mcp', '--model', 'fake/m'], { cwd, env });
  let out = ''; pi.stdout.on('data', (d) => { out += d; }); pi.stderr.on('data', (d) => { out += d; });
  const until = async (ok) => { for (let i = 0; i < 200 && !ok(); i++) await wait(100); };
  const prompt = (message) => pi.stdin.write(`${JSON.stringify({ type: 'prompt', message })}\n`);
  try {
    prompt('TRY'); await until(() => results.parent.length >= 3); await wait(300);
    prompt('LAUNCH'); await until(() => results.launch && (broken || results.child.length >= 3)); await wait(500);
    const before = results.parent.length;
    prompt('TRY again'); await until(() => results.parent.length >= before + 3);
    results.after = results.parent.slice(before); results.parent = results.parent.slice(0, 3); results.out = out;
    results.wrote = fs.existsSync(path.join(cwd, 'node_modules'));
    return results;
  } finally {
    pi.kill(); server.closeAllConnections(); server.close(); await wait(300);
    fs.rmSync(base, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  }
}
const blocked = (r) => [
  /No such file/.test(r[0] ?? 'No such file') ? 'RAN' : 'blocked',
  /not a git repository/.test(r[1] ?? 'not a git repository') ? 'RAN' : 'blocked',
  /is protected/.test(r[2] ?? '') ? 'blocked' : 'RAN',
];
const ALL = ['blocked', 'blocked', 'blocked'];
const show = (r) => JSON.stringify({ parent: r.parent, child: r.child, launch: r.launch.slice(0, 600), after: r.after }, null, 1);

test('subagent guards', { concurrency: true }, async (t) => {
  await Promise.all([
    t.test('foreground child: all three guards apply, and the parent keeps its own', async () => {
      const r = await run();
      assert.deepEqual(blocked(r.parent), ALL, show(r));
      assert.deepEqual(blocked(r.child), ALL, show(r));
      assert.deepEqual(blocked(r.after), ALL, show(r));
      assert.equal(r.wrote, false);
    }),
    t.test('background child: guards still apply', async () => {
      const r = await run({ async: true });
      assert.deepEqual(blocked(r.child), ALL, show(r));
    }),
    t.test('a guard that cannot be registered blocks the launch', async () => {
      const r = await run({ broken: true });
      assert.equal(r.child.length, 0, show(r));
      assert.match(r.launch, /Subagents are blocked/, show(r));
    }),
    t.test('control: without the extension a foreground child is unguarded', async () => {
      const r = await run({ guards: false });
      assert.deepEqual(blocked(r.child), ['RAN', 'RAN', 'RAN'], show(r));
    }),
  ]);
});
