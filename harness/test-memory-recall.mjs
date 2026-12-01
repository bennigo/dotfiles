#!/usr/bin/env node
// H-015: test the actual reader, startup handler and recall tool in a temporary HOME.
// Run: node --experimental-strip-types --no-warnings --test harness/test-memory-recall.mjs
import assert from 'node:assert/strict';
import * as fs from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { after, test } from 'node:test';

const root = path.dirname(fileURLToPath(import.meta.url));
const bridge = process.env.PI_BRIDGE_TS || path.join(root, '../pi/.config/pi/agent/extensions/bgo-toolkit/memory-bridge.ts');
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'h015-memory-'));
after(() => fs.rmSync(tmp, { recursive: true, force: true }));
const source = fs.readFileSync(bridge, 'utf8');
// Schema construction is not under test. Stub only TypeBox's three schema builders,
// leaving the complete real factory/tool implementations and Node filesystem I/O intact.
const schemaImport = 'import { Type } from "typebox";';
assert.ok(source.includes(schemaImport), 'expected schema import for isolated loading');
const modulePath = path.join(tmp, 'bridge.mts');
fs.writeFileSync(modulePath, source.replace(schemaImport,
  'const Type = { Object: (v: unknown) => v, Optional: (v: unknown) => v, String: (v: unknown) => v };')
  + '\nexport { getMemoryDir, listMemories };\n');
const oldHome = process.env.HOME;
let factory, getMemoryDir, listMemories;
try {
  process.env.HOME = path.join(tmp, 'home');
  ({ default: factory, getMemoryDir, listMemories } = await import(pathToFileURL(modulePath).href));
} finally {
  if (oldHome === undefined) delete process.env.HOME;
  else process.env.HOME = oldHome;
}

function fixture(name, files = {}) {
  const cwd = `/h015/${name}`;
  const dir = getMemoryDir(cwd);
  fs.mkdirSync(dir, { recursive: true });
  for (const [filename, content] of Object.entries(files)) fs.writeFileSync(path.join(dir, filename), content);
  return { cwd, dir };
}
function entry(name, description, body = 'Genuine entry body') {
  return `---\nname: ${name}\ndescription: ${description}\nmetadata:\n  type: project\n---\n${body}\n`;
}
async function runtime(cwd) {
  const tools = new Map(), handlers = new Map(), notices = [];
  factory({
    registerTool(tool) { tools.set(tool.name, tool); },
    on(event, handler) { handlers.set(event, handler); },
  });
  assert.ok(handlers.has('session_start'));
  assert.ok(tools.has('memory_recall'));
  await handlers.get('session_start')({}, { cwd, ui: { notify: (text) => notices.push(text) } });
  return {
    notices,
    recall: (filter) => tools.get('memory_recall').execute('h015-fixture', { filter }),
  };
}

test('missing memory directory stays empty for discovery, startup and recall', async () => {
  const cwd = '/h015/missing';
  assert.equal(fs.existsSync(getMemoryDir(cwd)), false);
  assert.deepEqual(listMemories(cwd), []);
  const app = await runtime(cwd);
  assert.match(app.notices[0], /no memories yet/);
  const result = await app.recall();
  assert.deepEqual(result.details, { count: 0 });
  assert.equal(result.content[0].text, 'No saved memories for this project.');
  assert.equal(fs.existsSync(getMemoryDir(cwd)), false, 'recall must not create a memory tree');
});

test('index/chapter-only tree is empty, even when chapters have valid entry frontmatter', async () => {
  const { cwd } = fixture('structure-only', {
    'MEMORY.md': '# Index\n- [Chapter](MEMORY-agents.md)\n',
    'MEMORY-agents.md': entry('structure-only-chapter', 'Not a genuine entry'),
    'MEMORY-archive.md': '# Archive\n',
    'MEMORYunsorted.md': entry('structure-only-unsorted', 'All MEMORY*.md names are reserved'),
    '.lock': '',
  });
  assert.deepEqual(listMemories(cwd), []);
  const app = await runtime(cwd);
  assert.match(app.notices[0], /no memories yet/);
  assert.deepEqual((await app.recall('structure-only')).details, { count: 0 });
});

test('excluded MEMORY paths are skipped before attempting to read their contents', () => {
  const { cwd, dir } = fixture('skip-before-read');
  fs.mkdirSync(path.join(dir, 'MEMORY-directory.md'));
  fs.symlinkSync(path.join(dir, 'does-not-exist'), path.join(dir, 'MEMORY-dangling.md'));
  assert.deepEqual(listMemories(cwd), [], 'directory/dangling symlink would throw if read');
});

test('genuine metadata and filename fallback survive alongside structural and non-md files', () => {
  const { cwd, dir } = fixture('mixed', {
    'MEMORY.md': '# Index\n',
    'MEMORY-topic.md': entry('not-an-entry', 'Excluded chapter'),
    'alpha.md': entry('alpha-rule', 'Alpha description'),
    'legacy.md': 'Legacy body without frontmatter\n',
    'skip.txt': 'Not markdown',
    'skip.MD': 'Previously ignored uppercase extension',
    '.lock': '',
  });
  assert.deepEqual(listMemories(cwd).sort((a, b) => a.name.localeCompare(b.name)), [
    { name: 'alpha-rule', description: 'Alpha description', path: path.join(dir, 'alpha.md') },
    { name: 'legacy', description: '', path: path.join(dir, 'legacy.md') },
  ]);
});

test('registered recall/startup counts and case-insensitive filters include genuine entries only', async () => {
  const files = {
    'MEMORY.md': '# STRUCTURE_ONLY_SENTINEL\n',
    'MEMORY-agents.md': entry('structure-only-sentinel', 'STRUCTURE_ONLY_SENTINEL'),
    'alpha.md': entry('Alpha-rule', 'First policy', 'Alpha body'),
    'beta.md': entry('Beta-rule', 'Second NEEDLE policy', 'Beta body'),
  };
  const { cwd, dir } = fixture('tool', files);
  const app = await runtime(cwd);
  assert.match(app.notices[0], /2 memory\(s\)/);
  const all = await app.recall();
  assert.deepEqual(all.details, { count: 2, total: 2 });
  assert.match(all.content[0].text, /Project Memories \(2\)/);
  assert.match(all.content[0].text, /Alpha body/);
  assert.match(all.content[0].text, /Beta body/);
  assert.doesNotMatch(all.content[0].text, /STRUCTURE_ONLY_SENTINEL/i);
  const byName = await app.recall('ALPHA');
  assert.deepEqual(byName.details, { count: 1, total: 2 });
  assert.match(byName.content[0].text, /showing 1 of 2 memories/);
  assert.deepEqual((await app.recall('needle')).details, { count: 1, total: 2 });
  const byChapter = await app.recall('structure-only');
  assert.deepEqual(byChapter.details, { count: 0, total: 2 });
  assert.match(byChapter.content[0].text, /showing 0 of 2 memories/);
  for (const [filename, content] of Object.entries(files)) {
    assert.equal(fs.readFileSync(path.join(dir, filename), 'utf8'), content, 'reader must not rewrite files');
  }
});

test('MEMORY*.md exclusion is literal and case-sensitive, not a substring match', () => {
  const { cwd } = fixture('literal-prefix', {
    'MEMORYanything.md': 'Excluded reserved prefix',
    'memory.md': 'Genuine lowercase filename',
    'note-MEMORY.md': 'Genuine filename with MEMORY in the middle',
  });
  assert.deepEqual(listMemories(cwd).map((m) => path.basename(m.path)).sort(), ['memory.md', 'note-MEMORY.md']);
});

test('symlinked memory directory keeps genuine entries discoverable', async () => {
  const target = path.join(tmp, 'vault-memory');
  fs.mkdirSync(target);
  fs.writeFileSync(path.join(target, 'MEMORY.md'), '# Index\n');
  fs.writeFileSync(path.join(target, 'MEMORY-vault.md'), entry('chapter', 'Structure'));
  fs.writeFileSync(path.join(target, 'shared.md'), entry('shared-rule', 'Shared entry'));
  const cwd = '/h015/symlink';
  const dir = getMemoryDir(cwd);
  fs.mkdirSync(path.dirname(dir), { recursive: true });
  fs.symlinkSync(target, dir);
  assert.equal(listMemories(cwd).length, 1);
  assert.equal(listMemories(cwd)[0].name, 'shared-rule');
  assert.deepEqual((await (await runtime(cwd)).recall()).details, { count: 1, total: 1 });
});
