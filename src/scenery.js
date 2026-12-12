import * as THREE from '../vendor/three.mjs';
import { BERTH_COUNT, RING_RADIUS, berthConnector, berthTransform } from './ring-grid.js';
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
      truss(dark, r + side * .44, -1.8, 2.85, 1.18, 1.74);
      truss(side === 1 ? teal : amber, r + side * 1.34, -1.75, 2.12, 0.34, 0.18);
      truss(dark, r, -.65, 1.24, 1.4, .94);
      truss(copper, r + side * .09, -.04, 1.28, .58, 1.05);
      truss(amber, r, .31, .82, .12, .64);
    }
    // A transverse tie sits beneath the shoe and its two lateral rails.
    truss(dark, RING_RADIUS, -2.88, 2.42, .7, 16.5);
    // A continuous Warren truss under the occupied deck, outside the hull.
    const rail = RING_RADIUS + 8.10;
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
  const ceramic = surface(0xe8e7db, .24, .40);
  const glass = surface(0x0d3951, .64, .14);
  const trim = surface(0xe96722, .45, .29);
  const carbon = surface(0x192836, .68, .32);
  const engine = luminous(0x74edff);
  const amber = luminous(0xffb34d);
  const ball = new THREE.SphereGeometry(.5, 20, 12);
  const tube = new THREE.CylinderGeometry(.5, .5, 1, 20);
  const cowl = new THREE.CylinderGeometry(.5, .32, 1, 20);
  // Positive X leads the flight path. Concentric collars hold the service
  // module, with a sealed inspection blister and a clear forward window.
  const spool = (mat, x, y, z, len, dia, shape = tube) =>
    place(mat, x, y, z, dia, len, dia, 0, Math.PI / 2, shape);
  spool(ceramic, .42, 0, 0, 4.46, 2.1, ball);
  spool(carbon, -1.12, 0, 0, 1.53, 1.95);
  spool(ceramic, -1.94, 0, 0, .36, 1.72, cowl);
  for (const x of [-1.8, -1.58, -1.04, -.76, -.48]) {
    spool(x === -1.58 ? trim : ceramic, x, 0, 0, x === -1.58 ? .26 : .09, 2.03);
  }
  spool(carbon, 1.18, .50, 0, 2.55, 1.61, ball);
  spool(glass, 1.2, .57, 0, 2.42, 1.55, ball);
  place(ceramic, 1.02, 1.08, 0, .2, .56, 1.31, 0, 0, ball);
  place(trim, -.5, 1.04, 0, .72, .19, .54);
  place(amber, -.54, 1.18, 0, .2, .10, .26);
  // Cantilevered twin service pods, shrouded bells and ceramic heat rings.
  for (const side of [-1, 1]) {
    const z = side * 1.56;
    for (const x of [-1.27, -.32]) {
      place(carbon, x, -.24, side, .38, .43, 1.13);
      place(trim, x, -.03, side * 1.21, .3, .14, .58);
    }
    spool(ceramic, -.72, -.27, z, 2.35, .83);
    spool(ceramic, .45, -.27, z, .92, .83, ball);
    spool(trim, -.2, -.27, z, .34, .87);
    spool(carbon, -1.69, -.27, z, .15, .86);
    spool(carbon, -2.03, -.27, z, .41, .66);
    spool(carbon, -2.45, -.27, z, .48, .95, cowl);
    spool(ceramic, -2.67, -.27, z, .09, .96);
    spool(engine, -2.72, -.27, z, .025, .71);
    place(ceramic, -1.27, .30, z, .64, .82, .11, 0, .38);
    place(trim, -1.43, .66, z, .65, .15, .15, 0, .38);
    place(side === 1 ? amber : engine, .12, -.27, z + side * .42, .25, .09, .045);
  }
  const craft = finish();
  const orbit = new THREE.Group();
  orbit.position.z = -RING_RADIUS;
  craft.position.set(0, 5.4, RING_RADIUS + 17);
  orbit.add(craft);
  return orbit;
}

// Deck windows, inspection collars and the crossheads between elevator rails.
// Batch by material so the forty-eight window bays share the same few draws.
export function spindleDetails() {
  const { place, finish, surface, luminous } = atelier();
  const ceramic = surface(0xcbdae0, .47, .32);
  const gasket = surface(0x152638, .56, .31);
  const foil = surface(0xce8b48, .64, .32);
  const windows = luminous(0xffce83);
  const nav = luminous(0x6fcce6);
  const barrel = new THREE.CylinderGeometry(.5, .5, 1, 48);
  const drum = (mat, y, d, h) => place(mat, 0, y, 0, d, h, d, 0, 0, barrel);
  drum(gasket, 0, 53.2, 6);
  for (const sign of [-1, 1]) {
    drum(ceramic, sign * 3.25, 53, .65);
    drum(gasket, sign * 8.3, 45, 8);
    drum(foil, sign * 12.6, 51, .9);
    drum(gasket, sign * 19, 56.7, 4);
    drum(ceramic, sign * 23.4, 45, .84);
    drum(foil, sign * 28.6, 37, 1.2);
    drum(gasket, sign * 29.7, 26, 1.2);
    drum(ceramic, sign * 31.1, 21, 2.2);
    drum(foil, sign * 35, 15.4, 1.5);
    drum(ceramic, sign * 54, 11.8, 3.7);
    drum(foil, sign * 57, 10, 2.3);
    drum(ceramic, sign * 67, 7.5, 2.3);
    drum(nav, sign * 68.6, 7.1, 1);
  }
  for (let i = 0; i < 48; i++) {
    const a = (i * Math.PI * 2) / 48;
    const detail = (mat, r, y, w, h, d) =>
      place(mat, Math.sin(a) * r, y, Math.cos(a) * r, w, h, d, a);
    for (const sign of [-1, 1]) {
      detail(i % 3 ? windows : nav, 28.4, sign * 19, 2.4, 1.38, .32);
      detail(i % 4 ? ceramic : foil, 22.6, sign * 8.3, 2.24, 6.3, .85);
    }
    if (i % 8) continue;
    for (let r = 32; r < RING_RADIUS - 10; r += 18) {
      detail(ceramic, r, -2.3, 10, 1.9, 1.4);
      detail(foil, r, .02, 5.6, 2.38, 1.4);
      detail(nav, r, 1.26, 3.6, .28, .57);
    }
  }
  return finish();
}

// Each concertina sleeve spans one pair of real flange ends. Only show
// a link when both modules are present in the current construction frame.
export function pressureLinks(items) {
  const built = new Map(items.filter((it) => it.built).map((it) => [it.id, it]));
  const links = [];
  for (const item of built.values()) {
    const tf = berthTransform(item.id);
    const next = built.get(`m${String((tf.index + 1) % BERTH_COUNT + 1).padStart(3, '0')}`);
    if (!next) continue;
    const pose = berthConnector(tf, item.geometry.bounds.max[0], -next.geometry.bounds.min[0]);
    links.push({ a: item.id, b: next.id, ...pose });
  }
  const root = new THREE.Group();
  const sleeve = new THREE.CylinderGeometry(.5, .5, 1, 20).rotateZ(Math.PI / 2);
  const temp = new THREE.Object3D();
  const layer = (color, diameter, reach, ribPositions) => {
    const mat = new THREE.MeshStandardMaterial({ color, metalness: .62, roughness: .37 });
    const batch = new THREE.InstancedMesh(sleeve, mat, links.length * ribPositions.length);
    root.add(batch);
    return (ids) => {
      let i = 0;
      for (const joint of links) {
        if (ids && (!ids.has(joint.a) || !ids.has(joint.b))) continue;
        temp.rotation.y = joint.angle;
        temp.scale.set(reach ?? joint.length + .44, diameter, diameter);
        for (const u of ribPositions) {
          const along = u * joint.length;
          temp.position.set(joint.x + Math.cos(joint.angle) * along, .15, joint.z - Math.sin(joint.angle) * along);
          temp.updateMatrix();
          batch.setMatrixAt(i++, temp.matrix);
        }
      }
      batch.count = i;
      batch.instanceMatrix.needsUpdate = true;
      batch.computeBoundingSphere();
    };
  };
  const layers = links.length ? [
    layer(0x283746, 2.05, null, [0]),
    layer(0xadc0cf, 2.21, .09, [-.36, -.18, .18, .36]),
    layer(0xcb8041, 2.29, .13, [0]),
  ] : [];
  function setVisibleIds(ids) { for (const paint of layers) paint(ids); }
  setVisibleIds();
  return { root, setVisibleIds };
}

// The spindle bearing and the six panels share the rotating frame. Panel
// joints are raised on both faces so the rear orbit reads as clearly.
export function radiatorWings(foil, graphite, alloy, nav) {
  const { place, finish } = atelier();
  const bearing = new THREE.CylinderGeometry(.5, .5, 1, 32);
  place(graphite, 0, 0, 0, 15.2, 2.5, 15.2, 0, 0, bearing);
  place(foil, 0, 0, 0, 15.6, .8, 15.6, 0, 0, bearing);
  for (let arm = 0; arm < 6; arm++) {
    const yaw = arm * Math.PI / 3;
    const roll = .22;
    const sin = Math.sin(yaw), cos = Math.cos(yaw);
    const panel = (mat, x, y, r, w, h, d) => {
      const side = x * Math.cos(roll) - y * Math.sin(roll);
      const up = x * Math.sin(roll) + y * Math.cos(roll);
      place(mat, sin * r + cos * side, up, cos * r - sin * side, w, h, d, yaw, roll);
    };
    panel(graphite, 0, 0, 54, 1.4, 1.4, 96);
    panel(foil, 0, 0, 62, 11.5, .35, 76);
    for (const side of [-1, 1]) {
      panel(alloy, 5.7 * side, 0, 62, .3, .52, 76.5);
      panel(alloy, side * .76, 0, 62, .25, .55, 76);
    }
    for (let j = 0; j <= 8; j++) panel(graphite, 0, 0, 24 + j * 9.5, 11.5, .48, .34);
    panel(alloy, 0, 0, 101, 3, 1.68, 1.4);
    panel(nav, 0, 0, 102, 1.7, 1.55, .76);
  }
  return finish();
}
