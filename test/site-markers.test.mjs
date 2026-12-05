import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from '../vendor/three.mjs';
import { createSiteMarkers } from '../src/site-markers.js';
import { berthTransform } from '../src/ring-grid.js';

test('docking gantries come and go with the live feed without leaving geometry behind', () => {
  const kit = createSiteMarkers();
  const mat = new THREE.MeshStandardMaterial();
  const gantries = [];
  for (let i = 1; i <= 40; i++) gantries.push(kit.gantry({ x: i * 10, z: 0, rotY: i * 0.1 }, mat));
  const geos = new Set();
  for (const g of gantries) g.traverse((o) => { if (o.geometry) geos.add(o.geometry); });
  assert.ok(geos.size <= 3, `40 gantries share ${geos.size} geometries`);
  for (const g of geos) assert.ok(kit.geometries().includes(g), 'only the kit owns gantry geometry');
});

test('a gantry keeps its frame: four 11.5 m posts, a beam across and a beacon that pulses from its own size', () => {
  const kit = createSiteMarkers();
  const tf = berthTransform('m012') ?? { x: 0, z: 0, rotY: 0 };
  const g = kit.gantry({ x: 0, z: 0, rotY: 0 }, new THREE.MeshStandardMaterial());
  g.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(g);
  assert.ok(Math.abs(box.min.y) < 1e-6);
  assert.ok(Math.abs(box.max.x - box.min.x - 23.6) < 1e-6);
  assert.ok(Math.abs(box.max.z - box.min.z - 13.6) < 1e-6);
  assert.ok(Math.abs(box.max.y - 13.6) < 1e-6);
  const { beacon } = g.userData;
  beacon.scale.set(0.5, 0.5, 0.5);
  beacon.updateMatrixWorld(true);
  const b = new THREE.Box3().setFromObject(beacon);
  assert.ok(Math.abs(b.max.x - b.min.x - 0.6) < 1e-6, 'a 1.2 m beacon at half pulse is 0.6 m');
  const placed = kit.gantry(tf, new THREE.MeshStandardMaterial());
  assert.equal(placed.position.x, tf.x);
  assert.equal(placed.rotation.y, tf.rotY);
});

test('disposing the kit frees the shared geometry', () => {
  const kit = createSiteMarkers();
  let disposed = 0;
  for (const geo of kit.geometries()) geo.addEventListener('dispose', () => { disposed += 1; });
  kit.dispose();
  assert.equal(disposed, kit.geometries().length);
});
