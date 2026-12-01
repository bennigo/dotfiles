#!/usr/bin/env node
// H-025 / H-021 review: actual installed policy manager/gate, no Gmail calls or credential reads.
// Run: node --test harness/test-ki-permissions.mjs
// Overrides: PI_PERMISSION_PACKAGE, PI_HOST_ENTRY, PI_PERMISSION_CONFIG.
import assert from 'node:assert/strict';
import * as fs from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';
import { createRequire } from 'node:module';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { after, test } from 'node:test';

const root = path.dirname(fileURLToPath(import.meta.url));
const agentDir = process.env.PI_CODING_AGENT_DIR || path.join(os.homedir(), '.config/pi/agent');
const installed = process.env.PI_PERMISSION_PACKAGE || path.join(agentDir, 'npm/node_modules/@gotgenes/pi-permission-system');
const hostEntry = process.env.PI_HOST_ENTRY || path.join(agentDir, 'install/releases',
  fs.readFileSync(path.join(agentDir, 'install/current-version'), 'utf8').trim(),
  'node_modules/@earendil-works/pi-coding-agent/dist/index.js');
// Pi supplies this host alias when loading extensions. Reproduce it rather than
// installing packages, stubbing permission behavior or importing a second host.
const { createJiti } = createRequire(path.join(agentDir, 'npm/package.json'))('jiti');
const jiti = createJiti(import.meta.url, {
  interopDefault: true,
  alias: { '@earendil-works/pi-coding-agent': hostEntry },
});
const { PermissionManager } = await jiti.import(path.join(installed, 'src/policy/permission-manager.ts'));
const { applyPermissionGate } = await jiti.import(path.join(installed, 'src/policy/permission-gate.ts'));
const { AutoApproval, AutoApprovingAuthorizer } = await jiti.import(path.join(installed, 'src/authority/auto-approval.ts'));
const { getPathPolicyValues } = await jiti.import(path.join(installed, 'src/access-intent/path-normalization.ts'));
const { posixPathFlavor } = await jiti.import(path.join(installed, 'src/path/path-flavor.ts'));

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'h025-policy-'));
after(() => fs.rmSync(tmp, { recursive: true, force: true }));
const configPath = process.env.PI_PERMISSION_CONFIG || path.join(root, '../pi/.config/pi/agent/extensions/pi-permission-system/config.json');
const config = JSON.parse(fs.readFileSync(configPath, 'utf8'));
const registryPath = path.join(root, '../mcp/servers.yaml');
const registryRead = spawnSync('python3', ['-I', '-c',
  'import json,sys,yaml; print(json.dumps(yaml.safe_load(open(sys.argv[1]))["servers"]))', registryPath], { encoding: 'utf8' });
assert.equal(registryRead.status, 0, registryRead.stderr);
const gmail = JSON.parse(registryRead.stdout).find((s) => s.name === 'gmail');
assert.equal(gmail.account, 'ki');
const writeTools = [...gmail.write_tools.deny, ...gmail.write_tools.ask];
assert.equal(new Set(writeTools).size, 13);
const fixtureAgentDir = path.join(tmp, 'agent');
const fixtureConfig = path.join(fixtureAgentDir, 'extensions/pi-permission-system/config.json');
fs.mkdirSync(path.dirname(fixtureConfig), { recursive: true });
fs.writeFileSync(fixtureConfig, JSON.stringify(config));
// Only fixture policy/config files can be loaded: no real agent/project overrides.
const manager = new PermissionManager({ agentDir: fixtureAgentDir });
const checkTool = (surface, input = {}) => manager.check({ kind: 'tool', surface, input });

const autoApprove = new AutoApproval(() => true);
autoApprove.applyLaunchFlag({ ui: { setStatus() {} } });
const autoGrant = autoApprove.grantFor({});
assert.ok(autoGrant, 'test must really enable the installed auto-approval implementation');
const approvingAuthorizer = new AutoApprovingAuthorizer(autoGrant);
let approvalCalls = 0;
async function gate(state) {
  return applyPermissionGate({
    state,
    promptForApproval: () => { approvalCalls += 1; return approvingAuthorizer.authorize(); },
    canGrantForSession: false,
    writeLog() {},
    logContext: {},
    decidedByRule: { kind: 'rule', origin: 'global', surface: 'mcp', pattern: 'fixture' },
    messages: { denyReason: 'H025 fixture deny', refusedReason: () => 'H025 fixture refusal' },
  });
}

test('all 13 native Gmail write tools resolve to deny, including exposure checks', () => {
  for (const tool of writeTools) {
    const name = `mcp__gmail__${tool}`;
    assert.equal(checkTool(name).state, 'deny', name);
    assert.equal(manager.getToolPermission(name), 'deny', name);
    assert.equal(manager.isToolFullyDenied(name), true, name);
  }
});

test('the same 13 writes are denied under explicit-server, qualified and prefixed proxy names', () => {
  for (const tool of writeTools) {
    for (const input of [{ server: 'gmail', tool }, { tool: `gmail:${tool}` }, { tool: `gmail_${tool}` }]) {
      assert.equal(checkTool('mcp', input).state, 'deny', JSON.stringify(input));
    }
  }
});

test('Gmail read tools and unrelated MCP operations retain their previous allow policy', () => {
  for (const tool of ['read_email', 'search_emails', 'list_email_labels', 'list_filters', 'get_filter']) {
    assert.equal(checkTool(`mcp__gmail__${tool}`).state, 'allow', tool);
    assert.equal(checkTool('mcp', { server: 'gmail', tool }).state, 'allow', tool);
  }
  assert.equal(checkTool('mcp__chrome_devtools__list_pages').state, 'allow');
});

test('both credential patterns deny both directions after real lexical path normalization, without opening a file', () => {
  for (const value of ['~/.gmail-mcp/probe.json', '~/.gmail-mcp/nested/probe.txt',
    '~/.config/mcp-gdrive/probe.json', path.join(os.homedir(), '.gmail-mcp/probe.json'),
    path.join(os.homedir(), '.config/mcp-gdrive/probe.json')]) {
    // The string-only manager consumes already-normalized values. Use the same
    // real helper as AccessPath rather than feeding it an unresolved '~' string.
    const values = getPathPolicyValues(value, { cwd: tmp }, posixPathFlavor);
    assert.ok(values.includes(value.replace(/^~/, os.homedir())));
    for (const surface of ['path_read', 'path_write']) {
      assert.equal(manager.check({ kind: 'path-values', surface, values }).state, 'deny', `${surface}: ${value}`);
    }
  }
  assert.equal(manager.check({ kind: 'path-values', surface: 'path_read', values: [path.join(tmp, 'ordinary.txt')] }).state, 'allow');
});

test('deny blocks before actual auto-approval; control ask is genuinely auto-approved', async () => {
  for (const tool of writeTools) {
    assert.equal((await gate(checkTool(`mcp__gmail__${tool}`).state)).action, 'block');
  }
  assert.equal(approvalCalls, 0, 'deny must never consult even an auto-approving authorizer');
  assert.equal((await gate('ask')).action, 'allow');
  assert.equal(approvalCalls, 1, 'control proves approval path was active, not stubbed to deny');
});

// Exercise the exact Python section added by H-021, with fake settings/projects.
const checker = fs.readFileSync(path.join(root, 'check-harness-contract.sh'), 'utf8');
const marker = checker.indexOf('# §9 KI boundary');
assert.ok(marker >= 0, 'H021 check section marker must exist');
// Extract the section's heredoc, not its argument list: H-021 now also passes harness_dir.
const python = checker.slice(marker).match(/<<'PY'\n([\s\S]*?)\nPY\n/);
assert.ok(python, 'H021 check section must be identifiable');
function contractFixture(name, mutate = () => {}, envOverrides = {}) {
  const home = path.join(tmp, name), project = path.join(home, 'project');
  const fixtureAgent = path.join(home, '.config/pi/agent');
  fs.mkdirSync(fixtureAgent, { recursive: true });
  // Borrow only installed code, never real policy or credentials. The subprocess
  // has its own HOME/agent dir and no real global-local/project/agent overrides.
  for (const directory of ['npm', 'install']) {
    fs.symlinkSync(path.join(agentDir, directory), path.join(fixtureAgent, directory));
  }
  fs.mkdirSync(path.join(project, '.pi'), { recursive: true });
  const cc = { permissions: {
    deny: gmail.write_tools.deny.map((t) => `mcp__gmail__${t}`),
    ask: gmail.write_tools.ask.map((t) => `mcp__gmail__${t}`),
  } };
  const pi = structuredClone(config), local = { permissions: { allow: [] } };
  const files = {
    '.claude/settings.json': cc,
    '.config/pi/agent/extensions/pi-permission-system/config.json': pi,
    '.claude.json': { projects: { [project]: {} } },
    'project/.claude/settings.local.json': local,
  };
  mutate({ cc, pi, local, files });
  for (const [relative, value] of Object.entries(files)) {
    const p = path.join(home, relative); fs.mkdirSync(path.dirname(p), { recursive: true });
    fs.writeFileSync(p, typeof value === 'string' ? value : JSON.stringify(value));
  }
  return spawnSync('python3', ['-I', '-', registryPath, home, root], {
    input: python[1], encoding: 'utf8',
    env: { ...process.env, HOME: home, PI_CODING_AGENT_DIR: fixtureAgent,
      PI_PERMISSION_PACKAGE: installed, PI_HOST_ENTRY: hostEntry, ...envOverrides },
  });
}

test('H021 checker judges effective policy: valid/redundant denies pass; gaps, shadowing and later scopes fail', () => {
  const good = contractFixture('complete');
  assert.equal(good.status, 0, good.stdout + good.stderr);
  assert.match(good.stdout, /denied in 2 scopes/, 'both global and fixture project must be evaluated');
  // Native targets also include qualified aliases. Removing a redundant exact
  // key is no longer a policy gap; all equivalent grants must be considered.
  const redundant = contractFixture('redundant-native-key', ({ pi }) => delete pi.permission.mcp.mcp__gmail__send_email);
  assert.equal(redundant.status, 0, redundant.stdout + redundant.stderr);
  for (const [name, expected, mutate] of [
    ['cc-deny-gap', /send_email not denied/, ({ cc }) => cc.permissions.deny.shift()],
    ['cc-ask-gap', /draft_email neither ask nor deny/, ({ cc }) => cc.permissions.ask.shift()],
    ['pi-deny-gap', /send_email → allow/, ({ pi }) => {
      for (const key of ['mcp__gmail__send_email', 'gmail:send_email', 'gmail_send_email']) delete pi.permission.mcp[key];
    }],
    ['pi-proxy-gap', /proxy .*gmail_send_email.* → allow/, ({ pi }) => delete pi.permission.mcp.gmail_send_email],
    ['pi-path-gap', /path_read .*gmail-mcp\/probe.json → allow/, ({ pi }) => delete pi.permission.path['~/.gmail-mcp/**']],
    ['pi-trailing-allow', /send_email → allow/, ({ pi }) => {
      delete pi.permission.mcp['*']; pi.permission.mcp['*'] = 'allow';
    }],
    ['pi-shadowed-path', /path_read .*gmail-mcp\/probe.json → allow/, ({ pi }) => {
      pi.permission.path['~/.gmail-mcp/*'] = 'allow';
    }],
    ['pi-shadowed-gdrive-path', /path_read .*mcp-gdrive\/credentials.json → allow/, ({ pi }) => {
      pi.permission.path['~/.config/mcp-gdrive/*'] = 'allow';
    }],
    ...[
      '.config/pi/agent/extensions/pi-permission-system/config.local.json',
      'project/.pi/extensions/pi-permission-system/config.json',
      'project/.pi/extensions/pi-permission-system/config.local.json',
    ].map((relative, index) => [`later-config-${index}`, /send_email → allow/, ({ files }) => {
      files[relative] = { permission: { mcp: 'allow' } };
    }]),
    ...[
      '.config/pi/agent/agents/h021-override.md',
      'project/.pi/agents/h021-override.md',
    ].map((relative, index) => [`later-agent-${index}`, /agent:h021-override: .*send_email → allow/, ({ files }) => {
      files[relative] = '---\npermission:\n  mcp: allow\n---\n';
    }]),
  ]) {
    const result = contractFixture(name, mutate);
    assert.equal(result.status, 1, `${name}: ${result.stdout}${result.stderr}`);
    assert.match(result.stdout, expected, `${name} must fail for its policy gap, not a broken fixture/loader`);
  }
  const unloadable = contractFixture('manager-unloadable', () => {}, { PI_PERMISSION_PACKAGE: path.join(tmp, 'missing-package') });
  assert.equal(unloadable.status, 1, unloadable.stdout + unloadable.stderr);
  assert.match(unloadable.stdout, /cannot evaluate effective policy \(fail closed\)/);
});

test('H021 checker rejects exact/wildcard project Gmail write allows and the known node bypass', () => {
  for (const [index, rule] of ['mcp__gmail__send_email', 'mcp__gmail__*', 'mcp__gmail',
    'Bash(NODE_PATH=~/.config/mcp-gmail/server/node_modules node:*)'].entries()) {
    const result = contractFixture(`project-bypass-${index}`, ({ local }) => local.permissions.allow.push(rule));
    assert.equal(result.status, 1, result.stdout + result.stderr);
    assert.match(result.stdout, /allow rule\(s\) bypass the gmail boundary/, 'must detect the project allow, not a loader failure');
    assert.match(result.stdout, /denied in 2 scopes/, 'effective Pi policy must still pass in this CC-only negative case');
  }
});
