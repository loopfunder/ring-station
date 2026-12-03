import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { verifyPartBundle } from '../tools/desk-check/module-part.mjs';
import { buildIndexData } from '../tools/registry/registry-format.mjs';

const ROOT = fileURLToPath(new URL('..', import.meta.url));

test('all eight founding Blender modules pass deterministic module-part verification', () => {
  const index = buildIndexData(ROOT, { local: true });
  assert.equal(index.counts.built, 8);
  assert.equal(index.counts.open, 23);
  for (const id of ['m001', 'm002', 'm003', 'm004', 'm005', 'm006', 'm007', 'm060']) {
    const it = index.items.find((x) => x.id === id);
    assert.ok(it && it.built, `expected ${id} to be accepted`);
    assert.ok(existsSync(join(ROOT, `shots/parts/${id}.jpg`)), `missing Cycles photo for ${id}`);
  }
  assert.ok(existsSync(join(ROOT, 'shots/world.jpg')));
  assert.ok(existsSync(join(ROOT, 'shots/world-mobile.jpg')));
});

test('module-part rejects missing flanges and disallowed bundle files', () => {
  const spec = JSON.parse(readFileSync(join(ROOT, 'desk/items/m004.json'), 'utf8')).spec;
  const bad = verifyPartBundle({
    itemId: 'm004',
    spec,
    files: [{ rel: 'evil.html', bytes: 10, text: '<script>' }],
  });
  assert.equal(bad.accepted, false);
});

test('static viewer uses vendored Three.js and zero innerHTML', () => {
  assert.equal(existsSync(join(ROOT, 'vendor/three.mjs')), true);
  for (const f of readdirSync(join(ROOT, 'src')).filter((x) => x.endsWith('.js'))) {
    const code = readFileSync(join(ROOT, 'src', f), 'utf8');
    assert.equal(/\.innerHTML\b/.test(code), false, `src/${f} must not use innerHTML`);
  }
});
