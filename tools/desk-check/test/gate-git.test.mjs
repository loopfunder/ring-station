// End-to-end gate runs against real git repositories built in a temp folder,
// the way CI uses it: a merge commit whose first parent is base, a name-status
// listing written to a file, and the gate CLI reading the repository as data.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { mkdtempSync, writeFileSync, mkdirSync, symlinkSync, readFileSync, existsSync, rmSync } from 'node:fs';

import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { makeWitness } from '../make-witnesses.mjs';

const GATE = join(dirname(fileURLToPath(import.meta.url)), '..', 'gate.mjs');
const MODULE = join(dirname(fileURLToPath(import.meta.url)), '..', 'module.mjs');
const FINAL = join(dirname(fileURLToPath(import.meta.url)), '..', 'final.mjs');

// This suite runs in a real checkout. Source-only workspaces can test the
// pure gate and checker without launching Git.
const ROOT = fileURLToPath(new URL('../../../', import.meta.url));
const hasCheckout = existsSync(new URL('../../../.git', import.meta.url));
const hasGit = hasCheckout && spawnSync('git', ['--version']).status === 0;
const gitSkip = !hasGit && 'requires a Git checkout and Git executable';

const project = {
  slug: 'test-project',
  check_name: 'desk-check',
  slots: [{ pattern: '^modules/(?<item>m[0-9]{3})\\.json$', item_id: '{item}', max_bytes: 32768 }],
  protected: ['tools/**', '.github/**', 'desk/**', 'package.json'],
};

function makeRepo(prChange, proj = project) {
  const root = mkdtempSync(join(ROOT, 'desk-gate-'));
  const repo = join(root, 'repo');
  mkdirSync(repo);
  const env = {
    ...process.env,
    HOME: root,
    GIT_CONFIG_NOSYSTEM: '1',
    GIT_AUTHOR_NAME: 't',
    GIT_AUTHOR_EMAIL: 't@example.invalid',
    GIT_COMMITTER_NAME: 't',
    GIT_COMMITTER_EMAIL: 't@example.invalid',
  };
  const git = (...args) => execFileSync('git', ['-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null', ...args], { cwd: repo, env, stdio: ['ignore', 'pipe', 'pipe'] }).toString();
  git('init', '-q', '-b', 'main', '--template=');
  mkdirSync(join(repo, 'modules'));
  writeFileSync(join(repo, 'modules', 'm001.json'), '{"id":"m001"}');
  git('add', '-A');
  git('commit', '-q', '-m', 'base');
  git('checkout', '-q', '-b', 'pr');
  prChange(repo, git);
  git('add', '-A');
  git('commit', '-q', '-m', 'pr');
  git('checkout', '-q', '--detach', 'main');
  git('merge', '-q', '--no-ff', '-m', 'merge', 'pr');
  const scratch = join(root, 'scratch');
  mkdirSync(scratch);
  writeFileSync(join(scratch, 'name-status.z'), execFileSync('git', ['diff', '--name-status', '-z', '--no-renames', 'HEAD^1', 'HEAD'], { cwd: repo, env, stdio: ['ignore', 'pipe', 'pipe'] }));
  writeFileSync(join(root, 'project.json'), JSON.stringify(proj));
  return { root, repo, scratch };
}

function runGate({ root, repo, scratch }, title, facts = {}) {
  // Only the variables git needs; the gate gets the title and the pull request
  // facts the way CI passes them.
  const r = spawnSync(process.execPath, [GATE, '--repo', join(repo, '.git'), '--name-status', join(scratch, 'name-status.z'), '--project', join(root, 'project.json'), '--out', scratch], {
    env: { PATH: process.env.PATH, TMPDIR: root, HOME: root, ...(title === undefined ? {} : { PR_TITLE: title }), ...facts },
    encoding: 'utf8',
  });
  return r;
}

// The two steps after the gate, as the workflow runs them: the module step only
// when the gate passed, the verdict step always.
// The merged modules the module step compares with stand in for base/modules.
function runRest({ root, scratch }, gateStatus, existing) {
  const opts = { env: { PATH: process.env.PATH }, encoding: 'utf8' };
  const base = join(root, 'base-modules');
  mkdirSync(base, { recursive: true });
  for (const [name, text] of Object.entries(existing ?? { 'm001.json': readFileSync(join(ROOT, 'modules', 'm001.json'), 'utf8') })) writeFileSync(join(base, name), text);
  const module = gateStatus === 0 ? spawnSync(process.execPath, [MODULE, '--gate', join(scratch, 'gate.json'), '--existing', base, '--out', scratch], opts) : null;
  const final = spawnSync(process.execPath, [FINAL, '--out', scratch, '--stage', 'module'], opts);
  return { module, final };
}

test('real git: a single added module passes and is extracted as data', { skip: gitSkip }, () => {
  const ctx = makeRepo((repo) => writeFileSync(join(repo, 'modules', 'm002.json'), '{"id":"m002"}'));
  try {
    const r = runGate(ctx, 'm002');
    assert.equal(r.status, 0, r.stdout + r.stderr);
    assert.match(r.stdout, /^GATE OK: modules\/m002\.json -> m002/m);
    assert.equal(readFileSync(join(ctx.scratch, 'submission.json'), 'utf8'), '{"id":"m002"}');
    const gate = JSON.parse(readFileSync(join(ctx.scratch, 'gate.json'), 'utf8'));
    assert.equal(gate.item_id, 'm002');
  } finally {
    rmSync(ctx.root, { recursive: true, force: true });
  }
});

test('real git: a symlink in the slot is rejected', { skip: gitSkip }, () => {
  const ctx = makeRepo((repo) => symlinkSync('/etc/passwd', join(repo, 'modules', 'm002.json')));
  try {
    const r = runGate(ctx, 'm002');
    assert.notEqual(r.status, 0);
    assert.match(r.stdout, /^REJECTED: .*regular file/m);
    assert.equal(existsSync(join(ctx.scratch, 'submission.json')), false);
    const v = JSON.parse(readFileSync(join(ctx.scratch, 'verdict.json'), 'utf8'));
    assert.equal(v.accepted, false);
  } finally {
    rmSync(ctx.root, { recursive: true, force: true });
  }
});

test('real git: modifying an existing module is rejected', { skip: gitSkip }, () => {
  const ctx = makeRepo((repo) => writeFileSync(join(repo, 'modules', 'm001.json'), '{"id":"m001","x":1}'));
  try {
    const r = runGate(ctx, 'm001');
    assert.notEqual(r.status, 0);
    assert.match(r.stdout, /^REJECTED: .*must be added/m);
  } finally {
    rmSync(ctx.root, { recursive: true, force: true });
  }
});

test('real git: a file name with a command substitution is rejected and nothing runs', { skip: gitSkip }, () => {
  const ctx = makeRepo((repo) => writeFileSync(join(repo, 'modules', '$(touch PWNED).json'), '{}'));
  try {
    const r = runGate(ctx, 'm002');
    assert.notEqual(r.status, 0);
    assert.match(r.stdout, /^REJECTED: .*path/m);
    assert.equal(existsSync(join(ctx.root, 'PWNED')), false);
    assert.equal(existsSync(join(ctx.scratch, 'PWNED')), false);
    assert.equal(r.stdout.trim().split('\n').filter((l) => l.startsWith('REJECTED')).length, 1);
  } finally {
    rmSync(ctx.root, { recursive: true, force: true });
  }
});

test('real git: two files are rejected', { skip: gitSkip }, () => {
  const ctx = makeRepo((repo) => {
    writeFileSync(join(repo, 'modules', 'm002.json'), '{}');
    writeFileSync(join(repo, 'package.json'), '{}');
  });
  try {
    const r = runGate(ctx, 'm002');
    assert.notEqual(r.status, 0);
    assert.match(r.stdout, /^REJECTED: .*exactly one file/m);
  } finally {
    rmSync(ctx.root, { recursive: true, force: true });
  }
});

test('gate CLI fails closed when the title is missing', { skip: gitSkip }, () => {
  const ctx = makeRepo((repo) => writeFileSync(join(repo, 'modules', 'm002.json'), '{}'));
  try {
    const r = runGate(ctx, undefined);
    assert.notEqual(r.status, 0);
    assert.match(r.stdout, /^REJECTED: /m);
  } finally {
    rmSync(ctx.root, { recursive: true, force: true });
  }
});

// Removals by the desk.
const DESK_BOT_ID = '363262555';
const withBot = { ...project, desk_bot_id: Number(DESK_BOT_ID) };
const deskEnv = () => ({ PR_AUTHOR_ID: DESK_BOT_ID, PR_HEAD_REPO: 'loopfunder/ring-station', PR_BASE_REPO: 'loopfunder/ring-station', PR_HEAD_REF: 'desk/remove-m001-0a1b2c3d' });
const removeP001 = (repo) => rmSync(join(repo, 'modules', 'm001.json'));

test('real git: a removal by the desk is accepted end to end (gate, module step, verdict)', { skip: gitSkip }, () => {
  const ctx = makeRepo(removeP001, withBot);
  try {
    const r = runGate(ctx, 'remove m001', deskEnv());
    assert.equal(r.status, 0, r.stdout + r.stderr);
    assert.match(r.stdout, /^GATE OK: removal of modules\/m001\.json -> m001$/m);
    const gate = JSON.parse(readFileSync(join(ctx.scratch, 'gate.json'), 'utf8'));
    assert.equal(gate.kind, 'remove');
    assert.equal(gate.path, 'modules/m001.json');
    assert.equal(gate.item_id, 'm001');
    assert.equal(gate.file, undefined, 'nothing is extracted for a removal');
    assert.equal(existsSync(join(ctx.scratch, 'submission.json')), false);
    const { module, final } = runRest(ctx, r.status);
    assert.equal(module.status, 0, module.stdout + module.stderr);
    assert.match(module.stdout, /^ACCEPTED: removal of modules\/m001\.json by the desk$/m);
    const v = JSON.parse(readFileSync(join(ctx.scratch, 'verdict.json'), 'utf8'));
    assert.deepEqual([v.stage, v.accepted, v.kind], ['module', true, 'remove']);
    assert.equal(final.status, 0, final.stdout + final.stderr);
    assert.match(final.stdout, /^ACCEPTED: m001$/m);
  } finally {
    rmSync(ctx.root, { recursive: true, force: true });
  }
});

test('real git: a removal fails the check when any one condition fails', { skip: gitSkip }, () => {
  const cases = [
    ['wrong author id', withBot, { PR_AUTHOR_ID: '1' }, /author/],
    ['missing desk_bot_id', project, {}, /desk_bot_id/],
    ['a fork as head', withBot, { PR_HEAD_REPO: 'mallory/ring-station' }, /head repository/],
    ['a branch not starting with desk/remove-', withBot, { PR_HEAD_REF: 'remove-m001' }, /branch/],
    ['facts missing from env', withBot, { PR_AUTHOR_ID: undefined, PR_HEAD_REPO: undefined, PR_BASE_REPO: undefined, PR_HEAD_REF: undefined }, /author/],
    ['a malformed author id', withBot, { PR_AUTHOR_ID: `${DESK_BOT_ID}\n::error::forged` }, /author/],
    ['a malformed branch', withBot, { PR_HEAD_REF: 'desk/remove-$(touch PWNED)' }, /branch/],
  ];
  for (const [name, proj, override, reason] of cases) {
    const ctx = makeRepo(removeP001, proj);
    try {
      const env = { ...deskEnv(), ...override };
      for (const k of Object.keys(env)) if (env[k] === undefined) delete env[k];
      const r = runGate(ctx, 'm001', env);
      assert.notEqual(r.status, 0, name);
      assert.match(r.stdout, reason, name);
      assert.equal(r.stdout.trim().split('\n').filter((l) => l.startsWith('REJECTED')).length, 1, name);
      assert.ok(!/^::/m.test(r.stdout), `${name}: no workflow command can be started from the output`);
      assert.equal(existsSync(join(ctx.scratch, 'gate.json')), false, name);
      assert.equal(existsSync(join(ctx.root, 'PWNED')), false);
      const { final } = runRest(ctx, r.status);
      assert.notEqual(final.status, 0, name);
      assert.match(final.stdout, /^REJECTED: /m);
    } finally {
      rmSync(ctx.root, { recursive: true, force: true });
    }
  }
});

test('real git: two deleted files, a deleted non-slot file, and a delete plus an add are rejected', { skip: gitSkip }, () => {
  const cases = [
    ['two deleted files', (repo) => (writeFileSync(join(repo, 'modules', 'm002.json'), '{}'), null), (repo) => (rmSync(join(repo, 'modules', 'm001.json')), rmSync(join(repo, 'modules', 'm002.json'))), /exactly one file/],
    ['a deleted file outside a slot', (repo) => writeFileSync(join(repo, 'NOTES.md'), 'x'), (repo) => rmSync(join(repo, 'NOTES.md')), /not a slot/],
    ['a delete plus an add', null, (repo) => (rmSync(join(repo, 'modules', 'm001.json')), writeFileSync(join(repo, 'modules', 'm002.json'), '{}')), /exactly one file/],
  ];
  for (const [name, extraBase, change, reason] of cases) {
    // Extra base files go in as a first pull request commit merged before the real one.
    const ctx = makeRepo((repo, git) => {
      if (extraBase) {
        extraBase(repo);
        git('add', '-A');
        git('commit', '-q', '-m', 'more base');
        git('checkout', '-q', 'main');
        git('merge', '-q', '--ff-only', 'pr');
        git('checkout', '-q', 'pr');
      }
      change(repo);
    }, withBot);
    try {
      const r = runGate(ctx, 'm001', deskEnv());
      assert.notEqual(r.status, 0, name);
      assert.match(r.stdout, reason, name);
      const { final } = runRest(ctx, r.status);
      assert.notEqual(final.status, 0, name);
    } finally {
      rmSync(ctx.root, { recursive: true, force: true });
    }
  }
});

test('real git: an added module passes end to end exactly as before, with the desk facts present or absent', { skip: gitSkip }, () => {
  const item = JSON.parse(readFileSync(join(ROOT, 'desk', 'items', 'm004.json'), 'utf8'));
  const module = JSON.stringify(makeWitness(item, 0));
  for (const facts of [{}, deskEnv(), { PR_AUTHOR_ID: 'junk', PR_HEAD_REPO: 'mallory/fork', PR_BASE_REPO: '', PR_HEAD_REF: 'main' }]) {
    const ctx = makeRepo((repo) => writeFileSync(join(repo, 'modules', 'm004.json'), module), withBot);
    try {
      const r = runGate(ctx, 'm004', facts);
      assert.equal(r.status, 0, r.stdout + r.stderr);
      assert.match(r.stdout, /^GATE OK: modules\/m004\.json -> m004/m);
      assert.equal(JSON.parse(readFileSync(join(ctx.scratch, 'gate.json'), 'utf8')).kind, 'add');
      const rest = runRest(ctx, r.status);
      assert.equal(rest.module.status, 0, rest.module.stdout);
      assert.equal(rest.final.status, 0, rest.final.stdout);
      assert.match(rest.final.stdout, /^ACCEPTED: m004$/m);
      // and the title rule still applies
      const bad = runGate(ctx, 'm003', facts);
      assert.notEqual(bad.status, 0);
      assert.match(bad.stdout, /title/);
    } finally {
      rmSync(ctx.root, { recursive: true, force: true });
    }
  }
});

test('real git: a renamed, recoloured copy of a merged module passes the gate but fails the check', { skip: gitSkip }, () => {
  const original = JSON.parse(readFileSync(join(ROOT, 'modules', 'm002.json'), 'utf8'));
  // Both ids use compatible limits. Use m014 as the second berth.
  const copy = { ...original, id: 'm014', title: 'My Module',
    shapes: original.shapes.map((shape) => ({ ...shape, material: 'amber' })).reverse() };
  const ctx = makeRepo((repo) => writeFileSync(join(repo, 'modules', 'm014.json'), JSON.stringify(copy)));
  try {
    const r = runGate(ctx, 'm014');
    assert.equal(r.status, 0, r.stdout + r.stderr);
    const { module, final } = runRest(ctx, r.status, { 'm002.json': JSON.stringify(original) });
    assert.notEqual(module.status, 0, module.stdout);
    assert.match(module.stdout, /^REJECTED: geometry is a copy of m002; create a different deck or solid layout$/m);
    assert.notEqual(final.status, 0);
    assert.match(final.stdout, /^REJECTED: geometry is a copy of m002/m);
  } finally {
    rmSync(ctx.root, { recursive: true, force: true });
  }
});

test('the module step refuses a gate.json of an unknown kind', () => {
  const root = mkdtempSync(join(ROOT, 'desk-module-'));
  try {
    for (const gate of [{ kind: 'weird', item_id: 'm001' }, { kind: 'remove', item_id: 'm001' }, { kind: 'remove', path: 'modules/m001.json' }]) {
      writeFileSync(join(root, 'gate.json'), JSON.stringify(gate));
      const r = spawnSync(process.execPath, [MODULE, '--gate', join(root, 'gate.json'), '--out', root], { env: { PATH: process.env.PATH }, encoding: 'utf8' });
      assert.notEqual(r.status, 0, JSON.stringify(gate));
      assert.match(r.stdout, /^REJECTED: /m);
      assert.equal(JSON.parse(readFileSync(join(root, 'verdict.json'), 'utf8')).accepted, false);
    }
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
