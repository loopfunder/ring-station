// Browser side of tools/make-renders.mjs: draws one installed module with the
// inspector's own hull, materials and lighting, and returns a WebP data URL.
import * as T from '../vendor/three/three.module.js';
import { stationPoint } from '../src/geometry.js';
import { LANES, SLICES } from '../src/station.js';
import { createHull, hullFinishes } from '../src/hull-render.js';
import { createDockModel } from '../src/dock-model.js';
import { dockView } from '../src/dock-views.js';
import { dockLamps, reflectionField } from '../src/dock-light.js';

const WIDTH = 320, HEIGHT = 172, SCALE = 2;

export async function renderModule(data) {
  const canvas = document.createElement('canvas');
  canvas.width = WIDTH * SCALE; canvas.height = HEIGHT * SCALE;
  const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: true });
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFShadowMap;
  const scene = new T.Scene();
  scene.environment = reflectionField();
  const aspect = WIDTH / HEIGHT;
  const camera = new T.OrthographicCamera(-aspect, aspect, 1, -1, .1, 400);
  const sky = new T.HemisphereLight('#d7e9ff', '#827575', .3);
  const key = new T.DirectionalLight('#ffe8ca', 3.5);
  const fill = new T.DirectionalLight('#96ccff', .62);
  const rim = new T.DirectionalLight('#ffb67d', 2.6);
  key.castShadow = true;
  key.shadow.mapSize.set(1024, 1024);
  Object.assign(key.shadow.camera, { left: -14, right: 14, top: 14, bottom: -14, near: .1, far: 90 });
  key.shadow.normalBias = .032;
  key.shadow.radius = 3.5;
  scene.add(sky, key, key.target, fill, fill.target, rim, rim.target);
  let model, target;
  if (data.id === 'm060') {
    let ready;
    const loaded = new Promise(done => { ready = done; });
    model = createDockModel(data, { onTextureReady: () => ready() });
    dockLamps(model);
    scene.add(model);
    model.updateMatrixWorld(true);
    const frame = dockView('exterior', aspect);
    const world = point => model.localToWorld(new T.Vector3(...point));
    target = world(frame.target);
    camera.position.copy(world(frame.eye));
    key.target.position.copy(world([0, 2, 0])); key.position.copy(world([-19, 13, 4]));
    fill.target.position.copy(key.target.position); fill.position.copy(world([12, 8, 4]));
    rim.target.position.copy(key.target.position); rim.position.copy(world([5, 12, -16]));
    sky.intensity = .55; fill.intensity = .85; key.intensity = 3.1; rim.intensity = 1.65;
    key.color.set('#ffdab4');
    scene.environmentIntensity = .52;
    await Promise.race([loaded, new Promise(done => setTimeout(done, 4000))]);
  } else {
    model = createHull(data, hullFinishes());
    scene.add(model);
    scene.environmentIntensity = .76;
    const berth = Number(data.id.slice(1));
    const [x, , z] = stationPoint(berth, SLICES / 2, LANES / 2, 0);
    const radial = new T.Vector3(x, 0, z).normalize();
    const tangent = new T.Vector3(-radial.z, 0, radial.x);
    target = new T.Vector3(x, 1.7, z);
    camera.position.copy(target).addScaledVector(radial, 19).addScaledVector(tangent, 10);
    camera.position.y += 24;
    const place = (light, r, t, h) => {
      light.target.position.copy(target);
      light.position.copy(target).addScaledVector(radial, r).addScaledVector(tangent, t);
      light.position.y += h;
    };
    place(key, 8, 18, 15); place(fill, 13, -12, 8); place(rim, -15, -8, 12);
  }
  camera.lookAt(target);
  camera.updateMatrixWorld(true);
  // Fit the orthographic frame to the model's projected vertices.
  model.updateMatrixWorld(true);
  const view = camera.matrixWorldInverse, p = new T.Vector3();
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
  model.traverse(part => {
    const position = part.isMesh && part.geometry.getAttribute('position');
    if (!position) return;
    for (let i = 0; i < position.count; i += 3) {
      p.fromBufferAttribute(position, i).applyMatrix4(part.matrixWorld).applyMatrix4(view);
      minX = Math.min(minX, p.x); maxX = Math.max(maxX, p.x); minY = Math.min(minY, p.y); maxY = Math.max(maxY, p.y);
    }
  });
  // The dock's crane parts are instanced; frame it as the inspector does.
  const dock = data.id === 'm060';
  const cx = dock ? 0 : (minX + maxX) / 2, cy = dock ? 0 : (minY + maxY) / 2;
  const half = dock ? dockView('exterior', aspect).halfHeight : Math.max((maxX - minX) / 2 / aspect, (maxY - minY) / 2) * 1.08;
  Object.assign(camera, { left: cx - half * aspect, right: cx + half * aspect, top: cy + half, bottom: cy - half });
  camera.updateProjectionMatrix();
  renderer.render(scene, camera);
  // Composite onto the plate colour used by the inspector and the old plans.
  const plate = document.createElement('canvas');
  plate.width = WIDTH; plate.height = HEIGHT;
  const ctx = plate.getContext('2d');
  const glow = ctx.createRadialGradient(plate.width * .5, plate.height * .45, 5, plate.width * .5, plate.height * .5, plate.width * .62);
  glow.addColorStop(0, '#34483f'); glow.addColorStop(1, '#1c2c26');
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, plate.width, plate.height);
  ctx.drawImage(canvas, 0, 0, WIDTH, HEIGHT);
  const url = plate.toDataURL('image/webp', .86);
  renderer.dispose();
  return url;
}
