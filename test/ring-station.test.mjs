import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { verifyPartBundle } from '../tools/desk-check/module-part.mjs';
import { buildIndexData } from '../tools/registry/registry-format.mjs';

const ROOT = fileURLToPath(new URL('..', import.meta.url));

test('reference Blender sector fixture passes deterministic module-part verification and registry builds cleanly', () => {
  const index = buildIndexData(ROOT, { local: true });
  assert.equal(index.counts.built + index.counts.open, index.counts.total);
  assert.ok(index.counts.total >= 30);

  const spec = JSON.parse(readFileSync(join(ROOT, 'desk/items/m001.json'), 'utf8')).spec;
  const gltfText = readFileSync(join(ROOT, 'test/fixtures/m001/part.gltf'), 'utf8');
  const metaText = readFileSync(join(ROOT, 'test/fixtures/m001/part.json'), 'utf8');
  const res = verifyPartBundle({
    itemId: 'm001',
    spec,
    files: [
      { rel: 'part.gltf', bytes: Buffer.byteLength(gltfText, 'utf8'), text: gltfText },
      { rel: 'part.json', bytes: Buffer.byteLength(metaText, 'utf8'), text: metaText },
    ],
  });
  assert.equal(res.accepted, true, `fixture rejected: ${res.reason}`);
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

test('static viewer uses vendored Three.js and zero innerHTML', async () => {
  assert.equal(existsSync(join(ROOT, 'vendor/three.mjs')), true);
  const THREE = await import('../vendor/three.mjs');
  const missing = [];
  for (const f of readdirSync(join(ROOT, 'src')).filter((x) => x.endsWith('.js'))) {
    const code = readFileSync(join(ROOT, 'src', f), 'utf8');
    assert.equal(/\.innerHTML\b/.test(code), false, `src/${f} must not use innerHTML`);
    for (const m of code.matchAll(/\bTHREE\.([A-Za-z_$][\w$]*)/g)) {
      if (THREE[m[1]] === undefined) missing.push(`${m[1]} (src/${f})`);
    }
  }
  assert.deepEqual(missing, [], `vendor/three.mjs lacks: ${missing.join(', ')}`);
});
