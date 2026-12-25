#!/usr/bin/env node
// pi-0038: with private mode on, nothing may go to a cloud model, whatever fails.
// Drives the real mode-router.ts handlers with a stubbed network and model registry.
// Run: node --experimental-strip-types --no-warnings --test harness/test-mode-router.mjs
import assert from 'node:assert/strict';
import * as path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { afterEach, test } from 'node:test';

const root = path.dirname(fileURLToPath(import.meta.url));
const file = process.env.MODE_ROUTER_TS || path.join(root, '../pi/.config/pi/agent/extensions/mode-router.ts');
const CLOUD = { provider: 'openai-codex', id: 'gpt-6.3-astra' };
const LOCAL = { provider: 'ollama', id: 'qwen3.5-32k:latest' };
const realFetch = globalThis.fetch;
afterEach(() => { globalThis.fetch = realFetch; });
let n = 0;

async function session({ ollama = true, local = true, setModel = 'ok', model = CLOUD, entries = [] } = {}) {
  const s = { ollama, setModel, model, entries, notes: [], editor: null, aborted: 0 };
  globalThis.fetch = async (url) => {
    if (String(url).includes('11434') && !s.ollama) throw new Error('refused');
    return {};
  };
  const handlers = new Map(), commands = new Map();
  const { default: factory } = await import(`${pathToFileURL(file).href}?n=${n++}`); // fresh state, like /reload
  factory({
    on: (e, h) => handlers.set(e, h),
    registerCommand: (name, c) => commands.set(name, c.handler),
    appendEntry: (customType, data) => entries.push({ type: 'custom', customType, data }),
    setModel: async (m) => {
      if (s.setModel === 'throw') throw new Error('no auth');
      if (s.setModel === 'false') return false;
      s.model = m;
      await handlers.get('model_select')?.({ model: m, source: 'set' }, s.ctx);
      return true;
    },
  });
  s.ctx = {
    get model() { return s.model; },
    modelRegistry: { find: (p, id) => (p === 'ollama' && !local ? undefined : { provider: p, id }) },
    sessionManager: { getEntries: () => entries },
    ui: { notify: (t) => s.notes.push(t), setEditorText: (t) => { s.editor = t; } },
    abort: () => { s.aborted++; },
  };
  s.emit = (e, ev = {}) => handlers.get(e)?.(ev, s.ctx);
  s.cmd = (name, args = '') => commands.get(name)(args, s.ctx);
  // Pi: an "input" result of handled stops the prompt; anything else sends it to the active model.
  s.prompt = async (text = 'secret', source = 'interactive') => {
    if ((await s.emit('input', { text, source }))?.action === 'handled') return 'blocked';
    await s.emit('before_agent_start', {});
    return s.model.provider;
  };
  // Pi 1.11 captures the model BEFORE session_before_compact and summarizes with that one (pi-0039).
  s.compact = async ({ during } = {}) => {
    const captured = s.model;
    await during?.();
    return (await s.emit('session_before_compact', {}))?.cancel ? 'cancelled' : captured.provider;
  };
  s.request = () => s.emit('before_provider_request', { payload: { model: s.model.id } });
  s.pick = async (m) => { s.model = m; await s.emit('model_select', { model: m, source: 'set' }); };
  await s.emit('session_start');
  return s;
}
const said = (s, re) => s.notes.some((t) => re.test(t));

test('off by default: prompts, requests and summaries pass untouched', async () => {
  const s = await session();
  assert.equal(await s.prompt(), 'openai-codex');
  assert.equal(await s.emit('before_provider_request', { payload: { model: CLOUD.id } }), undefined);
  assert.equal(await s.emit('session_before_compact'), undefined);
});

test('Ollama up: switches, then says ON and names the model', async () => {
  const s = await session();
  await s.cmd('private', 'on');
  assert.equal(s.model.provider, 'ollama');
  assert.ok(said(s, /Private mode ON.*qwen3\.5-32k/));
  assert.equal(await s.prompt(), 'ollama');
  assert.equal(await s.emit('before_provider_request', { payload: { model: LOCAL.id } }), undefined);
});

for (const [name, opts] of [
  ['Ollama down', { ollama: false }],
  ['no local model registered', { local: false }],
  ['setModel returns false', { setModel: 'false' }],
  ['setModel throws', { setModel: 'throw' }],
]) {
  test(`${name}: never says ON, blocks the prompt, keeps the text`, async () => {
    const s = await session(opts);
    await s.cmd('private', 'on');
    assert.ok(!said(s, /Private mode ON/), s.notes.join('\n'));
    assert.ok(said(s, /NOT ready/));
    assert.equal(await s.prompt('my secret'), 'blocked');
    assert.equal(s.editor, 'my secret');
    assert.equal(await s.prompt('x', 'extension'), 'blocked');
    assert.deepEqual(await s.emit('session_before_compact'), { cancel: true });
    assert.deepEqual(await s.emit('session_before_tree'), { cancel: true });
  });
}

test('a broken UI cannot turn a block into a send', async () => {
  const s = await session({ ollama: false });
  await s.cmd('private', 'on');
  s.ctx.ui = { notify() { throw new Error('ui'); }, setEditorText() { throw new Error('ui'); } };
  assert.equal(await s.prompt(), 'blocked');
});

test('Ollama comes back: the next prompt goes to it', async () => {
  const s = await session({ ollama: false });
  await s.cmd('private', 'on');
  assert.equal(await s.prompt(), 'blocked');
  s.ollama = true;
  assert.equal(await s.prompt(), 'ollama');
});

test('picking a cloud model while private does not leak', async () => {
  const s = await session();
  await s.cmd('private', 'on');
  s.model = CLOUD;
  await s.emit('model_select', { model: CLOUD, source: 'set' });
  assert.equal(await s.prompt(), 'ollama');
  s.model = CLOUD; s.ollama = false;
  assert.equal(await s.prompt(), 'blocked');
});

test('a request already under way for a cloud model is aborted and emptied', async () => {
  const s = await session();
  await s.cmd('private', 'on'); // active model is local now, the running turn is not
  assert.deepEqual(await s.emit('before_provider_request', { payload: { model: CLOUD.id, input: 'secret' } }), {});
  assert.equal(s.aborted, 1);
});

test('summary stays local after a local request', async () => {
  const s = await session();
  await s.cmd('private', 'on');
  assert.equal(await s.compact(), 'cancelled'); // nothing confirmed yet
  await s.prompt(); s.request();
  assert.equal(await s.compact(), 'ollama');
});

test('summary is cancelled when a cloud model was picked, even though Ollama is up', async () => {
  const s = await session();
  await s.cmd('private', 'on');
  await s.prompt(); s.request();
  await s.pick(CLOUD);
  assert.equal(await s.compact(), 'cancelled');
  await s.prompt(); s.request();
  assert.equal(await s.compact(), 'ollama');
});

test('summary is cancelled when the switch back happens in an earlier handler', async () => {
  const s = await session();
  await s.cmd('private', 'on');
  await s.prompt(); s.request();
  await s.pick(CLOUD);
  assert.equal(await s.compact({ during: () => s.prompt() }), 'cancelled');
});

test('branch summaries are always off in private mode; navigation without one is free', async () => {
  const s = await session();
  const tree = (userWantsSummary) => s.emit('session_before_tree', { preparation: { userWantsSummary } });
  assert.equal(await tree(true), undefined);
  await s.cmd('private', 'on');
  await s.prompt(); s.request(); // confirmed local, yet the model could change after this hook (pi-0040)
  assert.deepEqual(await tree(true), { cancel: true });
  assert.equal(await tree(false), undefined);
});

test('an unknown argument changes nothing', async () => {
  const s = await session({ ollama: false });
  await s.cmd('private', 'on');
  await s.cmd('private', 'status');
  assert.equal(await s.prompt(), 'blocked');
});

test('private mode survives /reload and resume, on or off', async () => {
  const entries = [];
  await (await session({ entries })).cmd('private', 'on');
  assert.equal(await (await session({ entries, ollama: false })).prompt(), 'blocked');
  const s = await session({ entries, model: LOCAL });
  assert.equal(s.model.provider, 'ollama');
  await s.cmd('private', 'off');
  assert.equal(await (await session({ entries })).prompt(), 'openai-codex');
});

test('/private off and /online release it', async () => {
  for (const c of [['private', 'off'], ['online', '']]) {
    const s = await session({ ollama: false });
    await s.cmd('private', 'on');
    await s.cmd(...c);
    assert.equal(await s.prompt(), 'openai-codex');
  }
});

test('/mode shows that it is blocking', async () => {
  const s = await session({ ollama: false });
  await s.cmd('private', 'on');
  await s.cmd('mode');
  assert.ok(said(s, /BLOCKING/));
});
