import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { checkModule, loadSpec } from '../tools/desk-check/module.mjs';

const seed = id => JSON.parse(readFileSync(new URL('../modules/' + id + '.json', import.meta.url)));
const check = (piece, spec, existing) => checkModule(JSON.stringify(piece), { expectedId: piece.id, spec, existing });

test('Farwatch has four deck cells beyond its shortest route, one below starter', () => {
  assert.match(check(seed('m003'), loadSpec('m004')).reason ?? '', /4 side deck cells.*at least 5/);
});

test('a mirrored concourse with one removed deck cell still falls inside the distance limit', () => {
  const spec = loadSpec('m004');
  const original = seed('m001');
  const reference = check(original, spec);
  assert.ok(reference.ok);
  original.floor.reverse();
  original.floor[2] = '...##..';
  const result = check(original, spec, [{ id: 'm001', fingerprint: reference.fingerprint }]);
  assert.match(result.reason ?? '', /m001.*distance.*12%/);
});

for (const [id, shortfall] of [
  ['m004', /1 distinct hull section.*at least 3/],
  ['m014', /0 side deck cells.*at least 8/],
  ['m024', /3 occupied hull levels.*at least 4/],
]) {
  test(id + ' has a passing study and a structurally valid shortcut that misses its tier', () => {
    const read = prefix => JSON.parse(readFileSync(new URL('./fixtures/modules/' + prefix + id + '.json', import.meta.url)));
    const spec = loadSpec(id);
    const full = check(read(''), spec);
    assert.ok(full.ok, full.reason);
    const lazy = read('lazy-');
    const { maxShapes, minSolidCells, minRouteCells } = spec;
    assert.ok(check(lazy, { maxShapes, minSolidCells, minRouteCells }).ok);
    assert.match(check(lazy, spec).reason, shortfall);
  });
}

test('only exact archived bytes receive the old berth limits on catalogue readback', async () => {
  const { catalogueSpec, evaluateModule } = await import('../tools/desk-check/module.mjs');
  const text = readFileSync(new URL('../modules/m003.json', import.meta.url), 'utf8');
  const exact = catalogueSpec(text, 'm003');
  assert.ok(checkModule(text, { expectedId: 'm003', spec: exact }).ok);
  assert.equal(catalogueSpec(text + ' ', 'm003').minSideCells, 5);
  assert.match(evaluateModule(text, { id: 'm003', local: true }).reason, /side deck/);
  assert.match(evaluateModule(text, { id: 'm003' }).reason, /reserved/);
});

test('pairwise distance uses the larger minimum, regardless of insertion order', () => {
  const spec = loadSpec('m004');
  const original = seed('m001');
  const peer = check(original, spec);
  original.floor[2] = '...##..';
  const result = check(original, { ...spec, minDistance: 1 }, [{ id: 'm001', fingerprint: peer.fingerprint, minDistance: 20 }]);
  assert.match(result.reason, /20%/);
});

test('turning an asymmetric hull end for end and moving one slab still matches its neighbour', () => {
  const original = seed('m002');
  const peer = check(original, loadSpec('m002'));
  for (const reverse of [false, true]) {
    for (const mirror of [false, true]) {
      const copy = structuredClone(original);
      copy.id = 'm014';
      copy.floor[5] = '....##.';
      if (reverse) copy.floor.reverse();
      if (mirror) copy.floor = copy.floor.map(row => [...row].reverse().join(''));
      for (const part of copy.shapes) {
        if (reverse) part.at[0] = 12 - part.at[0] - part.size[0];
        if (mirror) part.at[1] = 7 - part.at[1] - part.size[1];
      }
      const spec = loadSpec('m014');
      assert.ok(check(copy, spec).ok);
      assert.match(check(copy, spec, [{ id: 'm002', fingerprint: peer.fingerprint }]).reason, /m002.*distance 0.92%.*16%/);
    }
  }
});

test('an archived public slot would still use the current limits on a fresh addition', async t => {
  const { cpSync, mkdtempSync, readFileSync, writeFileSync, rmSync, mkdirSync } = await import('node:fs');
  const { fileURLToPath } = await import('node:url');
  const { join } = await import('node:path');
  const { createHash } = await import('node:crypto');
  const { evaluateModule } = await import('../tools/desk-check/module.mjs');
  const root = mkdtempSync(fileURLToPath(new URL('../.module-test-', import.meta.url)));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  cpSync(new URL('../desk', import.meta.url), join(root, 'desk'), { recursive: true });
  mkdirSync(join(root, 'modules'));
  const text = readFileSync(new URL('./fixtures/modules/lazy-m004.json', import.meta.url), 'utf8');
  const archive = { m004: { sha256: createHash('sha256').update(text).digest('hex'),
    spec: { maxShapes: 8, minSolidCells: 12, minRouteCells: 12 } } };
  writeFileSync(join(root, 'desk/legacy.json'), JSON.stringify(archive));
  const options = { root, id: 'm004' };
  assert.ok(evaluateModule(text, { ...options, local: true, catalogue: true }).ok);
  assert.match(evaluateModule(text, options).reason, /distinct hull section/);
  assert.match(evaluateModule(text + ' ', { ...options, local: true, catalogue: true }).reason, /distinct hull section/);
});
