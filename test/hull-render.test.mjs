import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import test from 'node:test';
import { Raycaster, Vector3 } from '../vendor/three/three.module.js';
import { stationPoint, CELL_SIZE } from '../src/geometry.js';
import { flangeCells, LANES, SLICES } from '../src/station.js';

const folder = new URL('../modules/', import.meta.url);
const pieces = readdirSync(folder).filter(name => /^m\d{3}\.json$/.test(name))
  .map(name => JSON.parse(readFileSync(new URL(name, folder))));

async function renderer() {
  const api = await import('../src/hull-render.js').catch(error => {
    if (error.code === 'ERR_MODULE_NOT_FOUND' && error.url?.endsWith('/src/hull-render.js')) return {};
    throw error;
  });
  assert.equal(typeof api.createHull, 'function', 'the inspector needs a renderer for authored surfaces');
  return api;
}

test('the hull and cutaway keep each occupied column, deck opening and flange at its published height', async () => {
  const { createHull, hullFinishes } = await renderer();
  const finishes = hullFinishes();
  const down = new Vector3(0, -1, 0);
  for (const piece of pieces) for (const cutaway of [false, true]) {
    const hull = createHull(piece, finishes, { cutaway });
    hull.updateMatrixWorld(true);
    const columns = piece.floor.map(row => [...row].map(c => c === '#' ? 0 : -Infinity));
    function occupy(s, r, y) {
      if (!cutaway || y < 2) columns[s][r] = Math.max(columns[s][r], y + 1);
    }
    for (const end of [0, SLICES - 1]) for (const cell of flangeCells(end)) occupy(...cell);
    for (const { at: [s,r,y], size: [w,d,h] } of piece.shapes)
      for (let a = s; a < s+w; a++) for (let b = r; b < r+d; b++)
        for (let c = y; c < y+h; c++) occupy(a,b,c);
    for (let s = 0; s < SLICES; s++) for (let r = 0; r < LANES; r++) {
      const start = new Vector3(...stationPoint(Number(piece.id.slice(1)), s+.5, r+.5, 8));
      const [hit] = new Raycaster(start, down).intersectObject(hull);
      const height = columns[s][r];
      const label = [piece.id, cutaway, s, r].join('/');
      if (Number.isFinite(height)) assert.ok(hit && Math.abs(hit.point.y - height*CELL_SIZE) < .03, label);
      else assert.equal(hit, undefined, label);
    }
  }
});

test('continuous ice glazing rolls into its sides and takes a sharper reflection than painted alloy', async () => {
  const { createHull, hullFinishes } = await renderer();
  const finishes = hullFinishes();
  const piece = pieces.find(p => p.id === 'm002');
  const hull = createHull(piece, finishes, { cutaway: false });
  const glass = hull.getObjectByName('ice');
  assert.ok(glass?.isMesh && glass.castShadow && glass.receiveShadow);
  assert.ok(glass.material.roughness < hull.getObjectByName('alloy').material.roughness);
  const normals = glass.geometry.getAttribute('normal');
  const slopes = new Set(Array.from({length: normals.count}, (_, i) => Math.round(normals.getY(i) * 100)));
  assert.ok([...slopes].filter(n => n > 5 && n < 95).length >= 3, 'multiple normals across the curved shoulder');
  assert.ok(glass.geometry.getAttribute('uv'), 'glazing has a continuous surface coordinate system');
});
