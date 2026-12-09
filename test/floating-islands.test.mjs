import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { verifyPartBundle } from '../tools/desk-check/module-part.mjs';

const ROOT = fileURLToPath(new URL('..', import.meta.url));

function addFloatingTriangleNode(gltfDoc) {
  const clone = structuredClone(gltfDoc);
  // Add a tiny standalone floating triangle at Y = +10.5 m (well clear of the hull)
  const verts = new Float32Array([
    0.0, 10.5, 0.0,
    0.4, 10.5, 0.0,
    0.2, 10.9, 0.2,
  ]);
  const bufBytes = Buffer.from(verts.buffer);
  const bufIdx = clone.buffers.length;
  clone.buffers.push({
    byteLength: bufBytes.length,
    uri: `data:application/octet-stream;base64,${bufBytes.toString('base64')}`,
  });
  const bvIdx = clone.bufferViews.length;
  clone.bufferViews.push({ buffer: bufIdx, byteOffset: 0, byteLength: bufBytes.length });
  const accIdx = clone.accessors.length;
  clone.accessors.push({
    bufferView: bvIdx,
    componentType: 5126,
    count: 3,
    type: 'VEC3',
    min: [0.0, 10.5, 0.0],
    max: [0.4, 10.9, 0.2],
  });
  const meshIdx = clone.meshes.length;
  clone.meshes.push({
    name: 'FloatingShard',
    primitives: [{ attributes: { POSITION: accIdx }, material: 0 }],
  });
  const nodeIdx = clone.nodes.length;
  clone.nodes.push({ name: 'FloatingShardNode', mesh: meshIdx });
  clone.scenes[clone.scene ?? 0].nodes.push(nodeIdx);
  return clone;
}

test('module-part checker accepts connected module m011 and rejects floating disconnected geometry', () => {
  const gltfText = readFileSync(join(ROOT, 'parts/m011/part.gltf'), 'utf8');
  const metaText = readFileSync(join(ROOT, 'parts/m011/part.json'), 'utf8');
  const spec = JSON.parse(readFileSync(join(ROOT, 'desk/items/m011.json'), 'utf8')).spec;

  const clean = verifyPartBundle({
    itemId: 'm011',
    spec,
    files: [
      { rel: 'part.gltf', text: gltfText, bytes: Buffer.byteLength(gltfText, 'utf8') },
      { rel: 'part.json', text: metaText, bytes: Buffer.byteLength(metaText, 'utf8') },
    ],
  });
  assert.equal(clean.accepted, true, clean.reason);
  assert.equal(clean.stats.floating_islands, 0);

  const tamperedText = JSON.stringify(addFloatingTriangleNode(JSON.parse(gltfText)));
  const rejected = verifyPartBundle({
    itemId: 'm012',
    spec,
    files: [
      { rel: 'part.gltf', text: tamperedText, bytes: Buffer.byteLength(tamperedText, 'utf8') },
      { rel: 'part.json', text: metaText, bytes: Buffer.byteLength(metaText, 'utf8') },
    ],
  });
  assert.equal(rejected.accepted, false);
  assert.match(rejected.reason, /floating\/disconnected triangle island/i);
});
