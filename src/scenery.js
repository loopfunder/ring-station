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
  const white = surface(0xdbe8ed, 0.48, 0.33);
  white.name = 'orbital truss';
  const lamp = spill(0x6bceff, 0.65);
  const plane = new THREE.PlaneGeometry();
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
    // A continuous Warren truss under the occupied deck, outside the hull.
    const rail = RING_RADIUS + 8;
    const half = Math.PI / BERTH_COUNT;
    const width = 2 * rail * Math.sin(half);
    const brace = (mat, x, y, r, w, h, d, roll = 0) =>
      place(
        mat,
        Math.sin(a) * r + Math.cos(a) * x,
        y,
        Math.cos(a) * r - Math.sin(a) * x - RING_RADIUS,
        w,
        h,
        d,
        a,
        roll,
      );
    for (const y of [-0.52, -3.66]) truss(white, rail * Math.cos(half), y, width + 0.08, 0.28, 0.42);
    for (let j = 0; j < 8; j++) {
      const x = ((j + 0.5) / 8 - 0.5) * width;
      brace(
        white,
        x,
        -2.09,
        rail * Math.cos(half),
        Math.hypot(width / 8, 3.14),
        0.19,
        0.18,
        (j % 2 ? 1 : -1) * Math.atan2(3.14, width / 8),
      );
    }
    place(
      lamp,
      Math.sin(a) * (rail + 1.62),
      -1.75,
      Math.cos(a) * (rail + 1.62) - RING_RADIUS,
      6,
      3,
      1,
      a,
      0,
      plane,
    );
    if (i % 3) continue;
    truss(dark, RING_RADIUS + 15, -3, 1.1, 1.1, 16);
    for (let j = 0; j < 5; j++) {
      const r = RING_RADIUS + 21 + j * 2.5;
      truss(copper, r, -3, 13.28, 0.27, 2.5);
      truss(cell, r, -2.82, 13, 0.15, 2.33);
      for (let n = -6; n <= 6; n++) brace(white, n * 1.06, -2.738, r, 0.035, 0.025, 2.3);
      truss(white, r, -2.738, 13, 0.025, 0.035);
      truss(teal, r, -2.7, 0.092, 0.1, 2.3);
    }
  }
  return finish();
}

// Soft falloff cards are instanced along with the fixtures. No full-frame postprocessing.
function spill(color, opacity) {
  const mat = new THREE.MeshBasicMaterial({
    color,
    transparent: true,
    opacity,
    side: THREE.DoubleSide,
    depthWrite: false,
    toneMapped: false,
  });
  if (typeof document === 'undefined') return mat;
  const c = document.createElement('canvas');
  c.width = c.height = 96;
  const ctx = c.getContext('2d');
  const falloff = ctx.createRadialGradient(48, 48, 0, 48, 48, 48);
  falloff.addColorStop(0, 'white');
  falloff.addColorStop(0.18, 'rgba(255,255,255,.58)');
  falloff.addColorStop(0.5, 'rgba(255,255,255,.18)');
  falloff.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = falloff;
  ctx.fillRect(0, 0, 96, 96);
  mat.map = new THREE.CanvasTexture(c);
  return mat;
}

// A maintenance tender follows an independent, exterior orbit above the solar arrays.
export function tender() {
  const { place, finish, surface, luminous } = atelier();
  const ceramic = surface(0xe8e7db, 0.24, 0.47);
  const glass = surface(0x0d3951, 0.71, 0.11);
  const trim = surface(0xe96722, 0.45, 0.29);
  const engine = luminous(0x74edff);
  const ball = new THREE.SphereGeometry(0.5, 16, 10);
  place(ceramic, 0, 0, 0, 5.3, 1.84, 2.1, 0, 0, ball);
  place(glass, 1, 0.5, 0, 2.5, 1.25, 1.74, 0, 0, ball);
  place(trim, -1.45, 0, 0, 0.6, 1.67, 1.92);
  for (const side of [-1, 1]) {
    place(ceramic, -0.8, -0.2, side * 1.41, 2.89, 0.66, 0.72);
    place(glass, -2.19, -0.2, side * 1.41, 0.62, 0.71, 0.8);
    place(engine, -2.54, -0.2, side * 1.41, 0.1, 0.54, 0.6);
    place(trim, -0.3, -0.2, side * 1.41, 0.57, 0.7, 0.76);
  }
  const craft = finish();
  const orbit = new THREE.Group();
  orbit.position.z = -RING_RADIUS;
  craft.position.set(0, 5.4, RING_RADIUS + 17);
  orbit.add(craft);
  return orbit;
}
