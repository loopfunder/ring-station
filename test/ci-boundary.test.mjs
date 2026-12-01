// Exercise the real pure gate, module CLI and final CLI in source-only runs.
// The kit's separate Git integration fixtures still run in an actual checkout.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { evaluateGate } from '../tools/desk-check/gate.mjs';
import { loadProject } from '../tools/desk-check/lib/common.mjs';
import { evaluateModule } from '../tools/desk-check/module.mjs';
import { makeItems } from '../tools/desk-check/make-items.mjs';
import { makeWitness } from '../tools/desk-check/make-witnesses.mjs';

const root = fileURLToPath(new URL('../', import.meta.url));
const modules = join(root, 'modules');
const project = loadProject(join(root, 'desk/project.json'));
const submission = () => makeWitness(makeItems()[0], 0);
const seed = (id) => readFileSync(join(modules, id + '.json'), 'utf8');

function fixture(t) {
  const directory = mkdtempSync(join(root, '.module-test-'));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const gateFile = join(directory, 'gate.json');
  const upload = (bytes, overrides = {}) => {
    writeFileSync(join(directory, 'submission.json'), bytes);
    writeFileSync(gateFile, JSON.stringify({
      kind: 'add', item_id: 'm004', path: 'modules/m004.json', file: 'submission.json',
      bytes: bytes.length, sha256: createHash('sha256').update(bytes).digest('hex'), ...overrides,
    }));
  };
  const node = (...args) => spawnSync(process.execPath, args, { cwd: root, encoding: 'utf8', timeout: 5000 });
  const references = join(directory, 'references');
  mkdirSync(references);
  writeFileSync(join(references, 'm001.json'), seed('m001'));
  const check = (existing = references) => node('tools/desk-check/module.mjs', '--gate', gateFile, '--existing', existing, '--out', directory);
  const final = (stage = 'module') => node('tools/desk-check/final.mjs', '--out', directory, '--stage', stage);
  return { directory, gateFile, upload, check, final, node };
}

test('real project configuration routes a single addition from gate through the final verdict', (t) => {
  const files = fixture(t);
  const bytes = Buffer.from(JSON.stringify(submission()));
  const path = 'modules/m004.json';
  const result = evaluateGate({
    project, title: 'm004', nameStatus: 'A\0' + path + '\0',
    git: {
      entryAt: (p) => p === path ? { mode: '100644', type: 'blob', oid: 'a'.repeat(40) } : null,
      existsOnBase: () => false, size: () => bytes.length, read: () => bytes,
    },
  });
  assert.equal(result.ok, true, result.reason);
  files.upload(result.bytes, { item_id: result.itemId, path: result.path });
  const checked = files.check();
  assert.equal(checked.status, 0, checked.stderr + checked.stdout);
  assert.match(checked.stdout, /^ACCEPTED: m004 \(6 shapes, 55 solid cells, 23 floor cells, 12-cell route\)/m);
  assert.equal(files.final().status, 0);
  assert.equal(files.final('gate').status, 1);
});

test('the final step rejects missing or non-accepted verdicts', (t) => {
  const files = fixture(t);
  assert.equal(files.final().status, 1);
  files.upload(Buffer.from('{}'));
  assert.equal(files.check().status, 1);
  assert.equal(files.final().status, 1);
});

test('the module step rejects a substituted file, an invalid gate path, and a missing base folder', (t) => {
  const files = fixture(t);
  const bytes = Buffer.from(JSON.stringify(submission()));
  for (const [fields, message] of [
    [{ sha256: '0'.repeat(64) }, /does not match gate/],
    [{ bytes: bytes.length - 1 }, /does not match gate/],
    [{ file: '../submission.json' }, /extracted submission/],
    [{ path: 'modules/m014.json' }, /matching berth/],
  ]) {
    files.upload(bytes, fields);
    const checked = files.check();
    assert.equal(checked.status, 1);
    assert.match(checked.stdout, message);
    assert.equal(files.final().status, 1);
  }
  files.upload(bytes);
  const checked = files.check(join(files.directory, 'missing'));
  assert.equal(checked.status, 1);
  assert.equal(files.final().status, 1);
});

test('UTF-8 gate bypass attempts still fail closed at the module CLI', (t) => {
  const files = fixture(t);
  for (const [bytes, reason] of [
    [Buffer.from([0xff]), /UTF-8/],
    [Buffer.from([0xef, 0xbb, 0xbf, 0x7b, 0x7d]), /byte order mark/],
    [Buffer.from([0]), /NUL/],
    [Buffer.from(' '.repeat(32769)), /too large to verify/],
  ]) {
    files.upload(bytes);
    const checked = files.check();
    assert.equal(checked.status, 1);
    assert.match(checked.stdout, reason);
  }
});

test('CI uses the assigned berth minimums and refuses unopened berths', (t) => {
  const files = fixture(t);
  for (const [id, reason] of [['m014', /shortest|at least 18 solid/], ['m034', /no base work item/]]) {
    files.upload(Buffer.from(JSON.stringify({ ...submission(), id })), { item_id: id, path: `modules/${id}.json` });
    const checked = files.check();
    assert.equal(checked.status, 1);
    assert.match(checked.stdout, reason);
  }
});

test('CI compares accepted geometry against base and fails closed on corrupt merged data', (t) => {
  const files = fixture(t);
  const existing = join(files.directory, 'modules');
  mkdirSync(existing);
  const original = JSON.parse(seed('m002'));
  const recolored = { ...original, id: 'm014', title: 'Different Title',
    shapes: original.shapes.map((shape) => ({ ...shape, material: 'amber' })).reverse() };
  files.upload(Buffer.from(JSON.stringify(recolored)), { item_id: 'm014', path: 'modules/m014.json' });
  writeFileSync(join(existing, 'm002.json'), JSON.stringify(original));
  assert.match(files.check(existing).stdout, /copy of m002/);
  writeFileSync(join(existing, 'm002.json'), '{}');
  assert.match(files.check(existing).stdout, /base module m002 is invalid/);
  assert.equal(files.final().status, 1);
});

test('base specs with missing limits or a mismatched path fail closed', (t) => {
  const files = fixture(t);
  const desk = join(files.directory, 'desk', 'items');
  mkdirSync(desk, { recursive: true });
  const item = makeItems()[0];
  for (const [change, reason] of [
    [{ spec: { maxShapes: 100, minSolidCells: 12, minRouteCells: 12 } }, /invalid base spec/],
    [{ spec: { maxShapes: 8, minSolidCells: 12, minRouteCells: 12 } }, /invalid base spec/],
    [{ spec: {} }, /invalid base spec/],
    [{ slot_path: 'modules/m005.json' }, /mismatched id or slot path/],
  ]) {
    writeFileSync(join(desk, 'm004.json'), JSON.stringify({ ...item, ...change }));
    const result = evaluateModule(JSON.stringify(submission()), { id: 'm004', root: files.directory });
    assert.match(result.reason, reason);
  }
});

test('only the desk passes the removal gate and the removal checker reads no submission', (t) => {
  const files = fixture(t);
  const path = 'modules/m001.json';
  const params = {
    project, nameStatus: 'D\0' + path + '\0',
    pr: { authorId: String(project.desk_bot_id), headRepo: 'loopfunder/ring-station', baseRepo: 'loopfunder/ring-station', headRef: 'desk/remove-m001-deadbeef' },
    git: { existsOnBase: (p) => p === path, entryAt: () => null, read: () => assert.fail('read on removal') },
  };
  assert.equal(evaluateGate({ ...params, pr: { ...params.pr, authorId: '42' } }).ok, false);
  const result = evaluateGate(params);
  assert.equal(result.kind, 'remove');
  writeFileSync(files.gateFile, JSON.stringify({ kind: result.kind, item_id: result.itemId, path: result.path }));
  const checked = files.check();
  assert.equal(checked.status, 0);
  assert.match(checked.stdout, /ACCEPTED: removal of modules\/m001/);
  assert.equal(files.final().status, 0);
});

test('the final CLI requires an explicit stage even if the stored verdict omits it', (t) => {
  const files = fixture(t);
  writeFileSync(join(files.directory, 'verdict.json'), JSON.stringify({ accepted: true, item_id: 'm004' }));
  const result = files.node('tools/desk-check/final.mjs', '--out', files.directory);
  assert.equal(result.status, 1);
  assert.match(result.stdout, /REJECTED/);
});
