#!/usr/bin/env node
// H-020: exercise the real writers in an isolated HOME; never inspect live memories.
// Run: node --experimental-strip-types --no-warnings harness/test-memory-lock.mjs
import assert from 'node:assert/strict';
import * as fs from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';
import { spawn, spawnSync } from 'node:child_process';
import { pathToFileURL, fileURLToPath } from 'node:url';
import { test } from 'node:test';

const root = path.dirname(fileURLToPath(import.meta.url));
const realHome = os.homedir();
const bridge = process.env.PI_BRIDGE_TS || path.join(root, '../pi/.config/pi/agent/extensions/bgo-toolkit/memory-bridge.ts');
const memorySh = process.env.MEMORY_SH || path.join(realHome, '.claude/skills/memory/scripts/memory.sh');
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'h020-memory-'));
const oldHome = process.env.HOME;
const children = new Set();
const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const source = fs.readFileSync(bridge, 'utf8');
const boundary = source.indexOf('\nexport default');
assert.ok(boundary > 0, 'bridge factory boundary must exist');
const modulePath = path.join(tmp, 'bridge.mts');
fs.writeFileSync(modulePath, source.slice(0, boundary).replace(/^import \{ Type \} from "typebox";\n/m, '')
  + '\nexport { getMemoryDir, withMemoryLock, saveMemory };\n');
process.env.HOME = path.join(tmp, 'home');
const { getMemoryDir, withMemoryLock, saveMemory } = await import(pathToFileURL(modulePath).href);
const cwd = '/h020/probe';
const dir = getMemoryDir(cwd);
fs.mkdirSync(dir, { recursive: true });
const lock = path.join(dir, '.lock');

function start(command, args, options = {}) {
  const child = spawn(command, args, { stdio: ['pipe', 'pipe', 'pipe'], ...options });
  children.add(child);
  let stdout = '', stderr = '';
  child.stdout.on('data', (data) => { stdout += data; });
  child.stderr.on('data', (data) => { stderr += data; });
  child.stdin.on('error', () => {});
  const done = new Promise((resolve, reject) => {
    child.once('error', reject);
    child.once('close', (code, signal) => {
      children.delete(child);
      resolve({ code, signal, stdout, stderr });
    });
  });
  // Register rejection handling immediately, even when a contention test awaits later.
  done.catch(() => {});
  return { child, done, output: () => stdout };
}
function shellSave(slug, body) {
  const proc = start('bash', [memorySh, 'save', 'project', slug, 'H020 test entry'], {
    env: { ...process.env, MEMORY_DIR_OVERRIDE: dir },
  });
  if (body !== undefined) proc.child.stdin.end(body);
  return proc;
}
async function waitFor(predicate, label, timeout = 3000) {
  const until = Date.now() + timeout;
  while (!predicate()) {
    assert.ok(Date.now() < until, `timed out: ${label}`);
    await delay(20);
  }
}
function unlocked() {
  return spawnSync('flock', ['--nonblock', lock, 'true']).status === 0;
}
async function shellHeld() {
  await waitFor(() => fs.existsSync(lock) && !unlocked(), 'memory.sh holds flock');
}

try {
  await test('save, strict frontmatter, duplicate refusal, index, persistent unlocked inode', async () => {
    const result = await saveMemory(cwd, 'Probe one\nBody', 'reference');
    const before = fs.readFileSync(result.filepath, 'utf8');
    assert.match(before, /metadata:\n  type: reference\n/);
    await assert.rejects(saveMemory(cwd, 'Probe one\nReplacement'), /already exists/);
    assert.equal(fs.readFileSync(result.filepath, 'utf8'), before);
    const idx = fs.readFileSync(path.join(dir, 'MEMORY.md'), 'utf8');
    assert.equal(idx.split('(probe-one.md)').length - 1, 1);
    assert.ok(fs.existsSync(lock), 'flock inode must persist after release');
    assert.ok(unlocked(), 'persistent file must not imply an active lock');
  });

  await test('memory.sh blocks Pi, including an old mtime; inode is never replaced', async () => {
    const writer = shellSave('shell-before-pi');
    let pending;
    try {
      await shellHeld();
      const inode = fs.statSync(lock).ino;
      const old = new Date(Date.now() - 60000);
      fs.utimesSync(lock, old, old);
      let settled = false;
      pending = saveMemory(cwd, 'Pi after shell\nBody').then(
        (value) => { settled = true; return { value }; },
        (error) => { settled = true; return { error }; },
      );
      await delay(250);
      assert.equal(settled, false, 'Pi must wait for the held advisory lock');
      assert.equal(fs.statSync(lock).ino, inode);
      assert.equal(fs.existsSync(path.join(dir, 'pi-after-shell.md')), false);
    } finally {
      writer.child.stdin.end('Shell body\n');
      assert.equal((await writer.done).code, 0);
      if (pending) assert.equal((await pending).error, undefined);
    }
  });

  await test('Pi blocks memory.sh until release on the same inode', async () => {
    let entered;
    const ready = new Promise((resolve) => { entered = resolve; });
    let release;
    const gate = new Promise((resolve) => { release = resolve; });
    const holder = withMemoryLock(dir, async () => { entered(); await gate; });
    let writer;
    try {
      await Promise.race([ready, holder]);
      const inode = fs.statSync(lock).ino;
      writer = shellSave('shell-after-pi', 'Shell body\n');
      await delay(250);
      assert.equal(writer.child.exitCode, null);
      assert.equal(fs.existsSync(path.join(dir, 'shell-after-pi.md')), false);
      assert.equal(fs.statSync(lock).ino, inode);
    } finally {
      release();
      await holder;
      if (writer) assert.equal((await writer.done).code, 0);
    }
  });

  await test('Pi can save immediately after memory.sh leaves an unlocked .lock', async () => {
    assert.equal((await shellSave('shell-left-lock', 'Body\n').done).code, 0);
    const inode = fs.statSync(lock).ino;
    await saveMemory(cwd, 'Pi reuses lock\nBody');
    assert.equal(fs.statSync(lock).ino, inode);
    assert.ok(unlocked());
  });

  await test('callback error releases the lock', async () => {
    await assert.rejects(withMemoryLock(dir, () => { throw new Error('fixture failure'); }), /fixture failure/);
    assert.ok(unlocked());
    await saveMemory(cwd, 'After failure\nBody');
  });

  await test('timeout does not run callback, steal a held lock, or change its inode', async () => {
    const writer = shellSave('shell-timeout');
    try {
      await shellHeld();
      const inode = fs.statSync(lock).ino;
      let called = false;
      await assert.rejects(withMemoryLock(dir, () => { called = true; }), /timed out/);
      assert.equal(called, false);
      assert.equal(fs.statSync(lock).ino, inode);
      assert.equal(unlocked(), false);
    } finally {
      writer.child.stdin.end('Body\n');
      assert.equal((await writer.done).code, 0);
    }
  });

  await test('missing flock fails closed and a later save can recover', async () => {
    const oldPath = process.env.PATH;
    try {
      process.env.PATH = path.join(tmp, 'no-binaries');
      await assert.rejects(saveMemory(cwd, 'No flock\nBody'), /flock/);
      assert.equal(fs.existsSync(path.join(dir, 'no-flock.md')), false);
    } finally { process.env.PATH = oldPath; }
    await saveMemory(cwd, 'After missing flock\nBody');
  });

  await test('mixed processes preserve every index line and refuse cross-writer duplicates', async () => {
    const jobs = Array.from({ length: 6 }, (_, n) => n % 2
      ? shellSave(`mixed-${n}`, 'Body\n').done.then((r) => assert.equal(r.code, 0))
      : saveMemory(cwd, `Mixed ${n}\nBody`));
    await Promise.all(jobs);
    await saveMemory(cwd, 'Cross duplicate\nOriginal body');
    const original = fs.readFileSync(path.join(dir, 'cross-duplicate.md'), 'utf8');
    assert.equal((await shellSave('cross-duplicate', 'Replacement\n').done).code, 3);
    assert.equal(fs.readFileSync(path.join(dir, 'cross-duplicate.md'), 'utf8'), original);
    assert.equal((await shellSave('shell-duplicate', 'Original shell body\n').done).code, 0);
    const shellOriginal = fs.readFileSync(path.join(dir, 'shell-duplicate.md'), 'utf8');
    await assert.rejects(saveMemory(cwd, 'Shell duplicate\nReplacement'), /already exists/);
    assert.equal(fs.readFileSync(path.join(dir, 'shell-duplicate.md'), 'utf8'), shellOriginal);
    const idx = fs.readFileSync(path.join(dir, 'MEMORY.md'), 'utf8');
    const entries = fs.readdirSync(dir).filter((f) => f.endsWith('.md') && f !== 'MEMORY.md');
    for (const entry of entries) assert.equal(idx.split(`](${entry})`).length - 1, 1, `${entry} indexed once`);
  });

  await test('parent crash releases helper lock without stale-file deletion', async () => {
    const worker = start(process.execPath, ['--experimental-strip-types', '--no-warnings', '--input-type=module', '-e',
      `import {withMemoryLock} from ${JSON.stringify(pathToFileURL(modulePath).href)};
       await withMemoryLock(${JSON.stringify(dir)}, async () => {
         process.stdout.write('HELD\\n'); await new Promise(() => {});
       });`]);
    try {
      await waitFor(() => worker.output().includes('HELD\n'), 'child holds memory lock');
      assert.equal(unlocked(), false);
      const inode = fs.statSync(lock).ino;
      worker.child.kill('SIGKILL');
      await worker.done;
      await waitFor(unlocked, 'orphaned helper exits on stdin EOF');
      assert.equal(fs.statSync(lock).ino, inode);
      await saveMemory(cwd, 'After parent crash\nBody');
    } finally { worker.child.kill('SIGKILL'); }
  });
} finally {
  for (const child of children) child.kill('SIGKILL');
  if (oldHome === undefined) delete process.env.HOME;
  else process.env.HOME = oldHome;
  fs.rmSync(tmp, { recursive: true, force: true });
}
