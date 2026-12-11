import * as THREE from '../vendor/three.mjs';
import { BERTH_COUNT, RING_RADIUS } from './ring-grid.js';
// Batch repeated details by material and geometry. Dimensions and pivots are in metres.
function atelier() {
  const root = new THREE.Group();
  const batches = new Map();
  const transform = new THREE.Object3D();
  const cube = new THREE.BoxGeometry();
  function place(material, x, y, z, w, h, d, yaw = 0, roll = 0, geometry = cube, pitch = 0) {
    if (!batches.has(material)) batches.set(material, new Map());
    const shapes = batches.get(material);
    if (!shapes.has(geometry)) shapes.set(geometry, []);
    transform.position.set(x, y, z);
    transform.rotation.set(pitch, yaw, roll, 'YXZ');
    transform.scale.set(w, h, d);
    transform.updateMatrix();
    shapes.get(geometry).push(transform.matrix.clone());
  }
  function finish() {
    for (const [mat, shapes] of batches) {
      for (const [geo, matrices] of shapes) {
        const batch = new THREE.InstancedMesh(geo, mat, matrices.length);
        matrices.forEach((matrix, index) => batch.setMatrixAt(index, matrix));
        batch.receiveShadow = !mat.isMeshBasicMaterial;
        batch.castShadow = !!mat.userData.casts;
        root.add(batch);
      }
    }
    return root;
  }
  const surface = (color, metalness = 0.06, roughness = 0.68, casts = false) =>
    new THREE.MeshStandardMaterial({ color, metalness, roughness, userData: { casts } });
  const luminous = (color) => new THREE.MeshBasicMaterial({ color, toneMapped: false });
  return { root, place, finish, surface, luminous };
}

export function buildScenery() {
  const { place, finish, surface, luminous } = atelier();
  // Port and starboard position lights and copper heat exchangers on the outboard keel.
  const teal = luminous(0x62e7ff),
    amber = luminous(0xff9961);
  const dark = surface(0x152331, 0.62, 0.32),
    copper = surface(0xcc8443, 0.68, 0.35);
  const cell = surface(0x233977, 0.42, 0.28);
  for (let i = 0; i < BERTH_COUNT; i++) {
    const a = ((i + 0.5) * Math.PI * 2) / BERTH_COUNT;
    const truss = (mat, r, y, w, h, d) =>
      place(mat, Math.sin(a) * r, y, Math.cos(a) * r - RING_RADIUS, w, h, d, a);
    for (const side of [-1, 1]) {
      const r = RING_RADIUS + side * 8;
      truss(dark, r, -1.8, 2.85, 1.18, 2.64);
      truss(side === 1 ? teal : amber, r + side * 1.34, -1.75, 2.12, 0.34, 0.18);
      truss(copper, r, 11.2, 1.28, 1.36, 1.44);
      truss(amber, r, 11.94, 0.82, 0.18, 0.64);
    }
    if (i % 3) continue;
    truss(dark, RING_RADIUS + 15, -3, 1.1, 1.1, 16);
    for (let j = 0; j < 5; j++) {
      const r = RING_RADIUS + 21 + j * 2.5;
      truss(copper, r, -3, 13.28, 0.27, 2.5);
      truss(cell, r, -2.82, 13, 0.15, 2.33);
      truss(teal, r, -2.7, 0.092, 0.1, 2.3);
    }
  }
  return finish();
}
