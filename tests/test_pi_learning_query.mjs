// Run: node --test tests/test_pi_learning_query.mjs
// Load the real extension, but replace python3 on PATH to capture CLI arguments.
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { homedir, tmpdir } from 'node:os';
import { join } from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { after, test } from 'node:test';

const piDir = process.env.PI_CODING_AGENT_DIR || join(homedir(), '.config/pi/agent');
const version = readFileSync(join(piDir, 'install/current-version'), 'utf8').trim();
const require = createRequire(join(piDir, 'install/releases', version, 'package.json'));
const { createJiti } = require('jiti');
const jiti = createJiti(import.meta.url, {
  moduleCache: false,
  alias: { typebox: require.resolve('typebox') },
});
const { default: register } = await jiti.import(fileURLToPath(
  new URL('../pi/.config/pi/agent/extensions/bgo-toolkit/vault.ts', import.meta.url),
));
const tools = new Map();
register({ on() {}, registerTool(tool) { tools.set(tool.name, tool); } });
const learningQuery = tools.get('learning_query');
assert.ok(learningQuery);

const bin = mkdtempSync(join(tmpdir(), 'pi-learning-query-test-'));
writeFileSync(join(bin, 'python3'), `#!${process.execPath}\nprocess.stdout.write(JSON.stringify(process.argv.slice(2)));\n`, { mode: 0o755 });
const originalPath = process.env.PATH;
process.env.PATH = `${bin}:${originalPath || ''}`;
after(() => {
  if (originalPath === undefined) delete process.env.PATH;
  else process.env.PATH = originalPath;
  rmSync(bin, { recursive: true, force: true });
});

async function capturedArgs(params) {
  const result = await learningQuery.execute('test', params, undefined, () => {});
  assert.notEqual(result.isError, true);
  const args = JSON.parse(result.content[0].text);
  assert.ok(args[0].endsWith('/learning-query.py'));
  return args.slice(1);
}

test('search sends the requested count and protects dash-prefixed queries', async () => {
  assert.deepEqual(await capturedArgs({ query: '--receiver', count: 5 }), ['-n', '5', '--', '--receiver']);
});

test('search defaults to ten results', async () => {
  assert.deepEqual(await capturedArgs({ query: 'receiver' }), ['-n', '10', '--', 'receiver']);
});

test('empty query explicitly requests recent entries', async () => {
  assert.deepEqual(await capturedArgs({ count: 3 }), ['--recent', '3']);
  assert.deepEqual(await capturedArgs({}), ['--recent', '10']);
});

test('next ID retains precedence over search and count', async () => {
  assert.deepEqual(await capturedArgs({ nextId: true, query: 'receiver', count: 3 }), ['--next-id', 'mj']);
});

test('count schema only accepts positive integers', () => {
  const schema = learningQuery.parameters.properties.count;
  assert.equal(schema.type, 'integer');
  assert.equal(schema.minimum, 1);
});
