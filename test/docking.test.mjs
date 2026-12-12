import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { sceneBounds } from '../tools/remix/lib.mjs';
import * as grid from '../src/ring-grid.js';
import * as labels from '../src/plate-layout.js';

function read(path) {
  return JSON.parse(readFileSync(new URL('../' + path, import.meta.url), 'utf8'));
}
const built = read('parts/index.json').items.filter((row) => row.built);

test('each occupied bay touches the imported floor and clears the underside of the flanges', () => {
  assert.ok(built.length);
  for (const item of built) {
    const real = sceneBounds(read(item.part.gltfUrl));
    const berth = grid.dockingProfile(item.geometry.bounds);
    assert.ok(Math.abs(berth.padY + berth.padHeight / 2 - real.min[1]) < 0.0001, item.id);
    assert.ok(berth.padY - berth.padHeight / 2 <= -3, item.id);
    assert.ok(berth.padHeight > 0 && berth.height > 0);
    for (const axis of [0, 2]) {
      assert.ok(Math.abs(berth.center[axis] - (real.min[axis] + real.max[axis]) / 2) < .001);
    }
  }
});

test('all corners of a selected module fit between the label and controls after a resize', () => {
  for (const item of [...built, {}]) {
    const profile = grid.dockingProfile(item.geometry?.bounds);
    for (const aspect of [.62, .89, 1.32, 1.65, 2.1]) {
      const fov = 42;
      const { distance, theta, polar } = grid.berthCamera(profile, aspect, fov);
      const half = Math.tan(Math.PI * fov / 360);
      for (const x of [-profile.half[0], profile.half[0]]) {
        for (const y of [-profile.half[1], profile.half[1]]) {
          for (const z of [-profile.half[2], profile.half[2]]) {
            const toward = x * Math.sin(theta) + z * Math.cos(theta);
            const depth = distance - toward * Math.sin(polar) - y * Math.cos(polar);
            const u = (x * Math.cos(theta) - z * Math.sin(theta)) / (depth * half * aspect);
            const v = (y * Math.sin(polar) - toward * Math.cos(polar)) / (depth * half);
            assert.ok(depth > .5 && Math.abs(u) <= .881, item.id);
            assert.ok(v <= .721 && v >= -.841, item.id);
          }
        }
      }
    }
  }
});

test('labels outside the viewport never beat a selected, fully legible plate', () => {
  const w = 296, h = 350;
  const box = { id: 'm004', x: 155, y: 16, w: 215, h: 41, depth: .5 };
  assert.equal(labels.visiblePlate(box, w, h), null);
  const active = labels.visiblePlate({ ...box, pinned: true }, w, h);
  assert.ok(active.y >= 49 && active.x - active.w / 2 >= 8);
  assert.equal(labels.visiblePlate({ ...box, y: 200, x: -85 }, w, h), null);
});

test('outer solar collectors clear all edges of the overview even at a narrow aspect', () => {
  const polar = 1.04, fov = 42;
  const tan = Math.tan(Math.PI * fov / 360);
  for (const aspect of [.5, .88, 1, 1.42, 1.78, 2.4]) {
    const d = grid.overviewDistance(aspect, fov, polar);
    for (let k = 0; k < 360; k++) {
      const az = k * Math.PI / 180;
      const r = grid.RING_RADIUS + 32.5;
      const x = Math.sin(az) * r, y = 7, z = Math.cos(az) * r;
      const depth = d - (y * Math.cos(polar) + z * Math.sin(polar));
      assert.ok(Math.abs(x / (depth * tan * aspect)) < .98, 'side of solar panel');
      assert.ok(Math.abs((y * Math.sin(polar) - z * Math.cos(polar)) / (depth * tan)) < .98, 'top or bottom of solar panel');
    }
  }
});

test('the construction gantry is seated on its bay and supports its beacon', async () => {
  const { createSiteMarkers } = await import('../src/site-markers.js');
  const THREE = await import('../vendor/three.mjs');
  const marker = createSiteMarkers();
  const tf = grid.berthTransform('m001');
  const gantry = marker.gantry(tf, new THREE.MeshStandardMaterial(), -2);
  gantry.updateMatrixWorld(true);
  const bounds = gantry.children.map((o) => new THREE.Box3().setFromObject(o));
  const structure = new Set(bounds.filter((b) => Math.abs(b.min.y + 2) < 1e-5));
  assert.equal(structure.size, 4);
  for (let i = 0; i < bounds.length; i++) {
    for (const box of bounds) if ([...structure].some((b) => b.intersectsBox(box))) structure.add(box);
  }
  assert.equal(structure.size, bounds.length);
});

test('all 60 nominal bays clear the next, even at the inner edge of the allowed envelope', () => {
  const half = Math.PI / grid.BERTH_COUNT;
  const limit = (grid.RING_RADIUS - 7.2) * Math.tan(half);
  assert.ok(limit > 12.2, 'allow a full 24.4 m module at its innermost corners');
  for (let i = 0; i < grid.BERTH_COUNT; i++) {
    const before = grid.berthTransform('m' + (i + 1));
    const after = grid.berthTransform('m' + ((i + 1) % grid.BERTH_COUNT + 1));
    const join = grid.berthConnector(before, 12, 12);
    const toBefore = Math.hypot(join.x - before.x, join.z - before.z);
    const toAfter = Math.hypot(join.x - after.x, join.z - after.z);
    assert.ok(Math.abs(toBefore - toAfter) < 1e-6);
    const along = (join.x - before.x) * Math.cos(join.angle) - (join.z - before.z) * Math.sin(join.angle);
    assert.ok(Math.abs(along - 12 * Math.cos(half) - join.length / 2) < 1e-6);
  }
});

test('pressure sleeves follow installed neighbours and hide during an empty replay', async () => {
  const { pressureLinks } = await import('../src/scenery.js');
  const links = pressureLinks(built);
  const ids = new Set(built.map((item) => item.id));
  const count = built.filter((item) =>
    ids.has(`m${String((grid.berthTransform(item.id).index + 1) % grid.BERTH_COUNT + 1).padStart(3, '0')}`)).length;
  if (count) {
    assert.equal(links.root.children[0].count, count);
    links.setVisibleIds(new Set());
    assert.ok(links.root.children.every((batch) => batch.count === 0));
    links.setVisibleIds(ids);
    assert.equal(links.root.children[0].count, count);
  }
  assert.equal(pressureLinks([]).root.children.length, 0);
});

test('the central spindle, heat exchangers and maintenance tender stay batched', async () => {
  const { spindleDetails, radiatorWings, tender } = await import('../src/scenery.js');
  const THREE = await import('../vendor/three.mjs');
  const mats = Array.from({ length: 4 }, () => new THREE.MeshStandardMaterial());
  for (const [group, cap] of [[spindleDetails(), 10], [radiatorWings(...mats), 6], [tender(), 18]]) {
    const box = new THREE.Box3().setFromObject(group);
    assert.ok(!box.isEmpty() && Number.isFinite(box.max.y));
    let batches = 0;
    group.traverse((obj) => {
      if (!obj.isMesh) return;
      assert.ok(obj.isInstancedMesh && obj.count);
      batches++;
    });
    assert.ok(batches > 0 && batches <= cap, batches + ' batches');
  }
});
