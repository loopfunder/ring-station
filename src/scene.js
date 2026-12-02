import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { BERTHS, SLICES, LANES, moduleId } from './station.js';
import { meshModule, stationPoint } from './geometry.js';

import { createHull, hullFinishes, ringHull } from './hull-render.js';
import { createDockModel } from './dock-model.js';
import { dockView } from './dock-views.js';
import { dockLamps, reflectionField } from './dock-light.js';

function renderMesh(data, material, options) {
  const { positions, colors } = meshModule(data, options);
  const rgb = new Float32Array(colors.length * 3);
  const palette = new Map();
  for (const [i, hex] of colors.entries()) {
    if (!palette.has(hex)) palette.set(hex, new THREE.Color(hex));
    palette.get(hex).toArray(rgb, i * 3);
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute('color', new THREE.BufferAttribute(rgb, 3));
  geometry.computeVertexNormals();
  const mesh = new THREE.Mesh(geometry, material);
  mesh.userData.id = data.id;
  return mesh;
}

function orbitGuide(modules) {
  const positions = [];
  const line = (a, b) => positions.push(...a, ...b);
  for (let berth = 1; berth <= BERTHS; berth++) {
    if (modules.has(moduleId(berth))) continue;
    const edge = (s, r) => stationPoint(berth, s, r, -1.2);
    for (const r of [0, LANES]) {
      for (let s = 1; s < SLICES - 1; s++) line(edge(s, r), edge(s + 1, r));
    }
    line(edge(1, 0), edge(1, LANES));
    line(edge(SLICES - 1, 0), edge(SLICES - 1, LANES));
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  return new THREE.LineSegments(geometry, new THREE.LineBasicMaterial({ color: '#45698a' }));
}

export function startScene(canvas, modules, { onInteract, onGraphicsChange, onProject, reduced = matchMedia('(prefers-reduced-motion: reduce)'), studio = false }) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  const scene = new THREE.Scene();
  scene.environment = reflectionField();
  scene.environmentIntensity = .67;
  const camera = new THREE.OrthographicCamera(-200, 200, 200, -200, 0.1, 1600);
  const orbit = new OrbitControls(camera, canvas);
  orbit.enablePan = false;
  orbit.enableDamping = !reduced.matches;
  reduced.addEventListener('change', () => {
    orbit.enableDamping = !reduced.matches;
    if (reduced.matches) orbit.autoRotate = false;
  });
  orbit.minZoom = 0.7;
  orbit.maxZoom = 3.8;
  orbit.autoRotateSpeed = 0.32;
  orbit.minPolarAngle = 0.18;
  orbit.maxPolarAngle = Math.PI - 0.18;
  orbit.addEventListener('start', onInteract);

  const sky = new THREE.HemisphereLight('#d7e9ff', '#827575', .95);
  scene.add(sky);
  const key = new THREE.DirectionalLight('#ffe8ca', 3.1);
  key.position.set(100, 200, -120);
  key.shadow.mapSize.set(1024,1024);
  Object.assign(key.shadow.camera, { left:-14, right:14, top:14, bottom:-14, near:.1, far:90 });
  key.shadow.normalBias = .032;
  key.shadow.bias = -.00015;
  key.shadow.radius = 3.5;
  scene.add(key, key.target);
  const fill = new THREE.DirectionalLight('#96ccff', 1.45);
  fill.position.set(-120, 65, 100);
  scene.add(fill, fill.target);
  const rim = new THREE.DirectionalLight('#ffb67d', 1.65);
  scene.add(rim, rim.target);

  const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.78, metalness: 0.15 });
  // The coarse cell mesh stays the click target; a rounded, shaded hull is
  // drawn in its place, built one module per frame once the ring is shown.
  const hidden = new THREE.MeshBasicMaterial({ visible: false });
  const ringFinish = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .42, metalness: .35 });
  let finishes;
  const overview = new THREE.Group();
  const pickables = [];
  let displayed = null;
  function setModules(next, arrivalTime = () => null) {
    if (displayed && displayed.size === next.size && [...next].every(([id,item]) => displayed.get(id) === item)) return;
    for (const part of [...overview.children]) {
      overview.remove(part);
      part.geometry.dispose();
      for (const child of part.children) child.geometry.dispose();
      if (part.isLineSegments) part.material.dispose();
    }
    if (selected && displayed.get(selected) !== next.get(selected)) initialized = false;
    dirty = true;
    displayed = new Map(next);
    modules = next;
    pickables.length = 0;
    for (const [id, { data }] of modules) {
      const berth = Number(id.slice(1));
      const mesh = renderMesh(data, material, {
        joinedA: modules.has(moduleId((berth + BERTHS - 2) % BERTHS + 1)),
        joinedB: modules.has(moduleId(berth % BERTHS + 1)),
      });
      mesh.userData.data = data;
      mesh.userData.arrived = arrivalTime(id);
      overview.add(mesh);
      pickables.push(mesh);
    }
    overview.add(orbitGuide(modules));
  }
  scene.add(overview);

  let viewName = 'exterior';
  const dockCache = new Map();
  let dirty = true;
  orbit.addEventListener('change', () => { dirty = true; });
  let selected = null;
  let cutaway = false;
  let selection;
  let initialized = false;
  let lost = false;
  let pickModule;
  let lastWidth = 0;
  let lastHeight = 0;

  function fit() {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!width || !height) return;
    const aspect = width / height;
    lastWidth = width;
    lastHeight = height;
    renderer.setSize(width, height, false);
    const vertical = selected === 'm060'
      ? dockView(viewName, aspect).halfHeight * (studio ? 1 : 1.1)
      : (selected ? 10.7 : 174) / Math.min(1, aspect);
    dirty = true;
    camera.left = -vertical * aspect;
    camera.right = vertical * aspect;
    camera.bottom = -vertical;
    camera.top = vertical;
    camera.updateProjectionMatrix();
  }

  function aim(id) {
    camera.zoom = 1;
    if (id === 'm060') {
      const frame = dockView(viewName, 1);
      selection.updateMatrixWorld(true);
      const world = point => selection.localToWorld(new THREE.Vector3(...point));
      orbit.target.copy(world(frame.target));
      camera.position.copy(world(frame.eye));
      key.target.position.copy(world([0, 2, 0]));
      key.position.copy(world([-19, 13, 4]));
      fill.target.position.copy(key.target.position);
      fill.position.copy(world([12, 8, 4]));
      rim.target.position.copy(key.target.position);
      rim.position.copy(world([5, 12, -16]));
    } else if (id) {
      const berth = Number(id.slice(1));
      const [x, , z] = stationPoint(berth, SLICES / 2, LANES / 2, 0);
      const radial = new THREE.Vector3(x, 0, z).normalize();
      const tangent = new THREE.Vector3(-radial.z, 0, radial.x);
      orbit.target.set(x, 1.7, z);
      camera.position.copy(orbit.target).addScaledVector(radial, 19).addScaledVector(tangent, 10);
      camera.position.y += 24;
      for (const light of [key, fill, rim]) light.target.position.copy(orbit.target);
      const lightAt = (light, r, t, height) => {
        light.position.copy(orbit.target).addScaledVector(radial,r).addScaledVector(tangent,t);
        light.position.y += height;
      };
      lightAt(key, 8, 18, 15);
      lightAt(fill, 13, -12, 8);
      lightAt(rim, -15, -8, 12);
      key.intensity = 3.5;
      rim.intensity = 2.6;
    } else {
      orbit.target.set(0, 0, 0);
      camera.position.set(205, 252, 34);
    }
    const dock = id === 'm060';
    key.castShadow = Boolean(id);
    sky.intensity = dock ? .55 : id ? .3 : .95;
    key.color.set(dock ? '#ffdab4' : '#ffe8ca');
    fill.intensity = dock ? .85 : id ? .62 : 1.45;
    scene.environmentIntensity = dock ? .52 : id ? .76 : .67;
    if (!id || dock) { key.intensity = 3.1; rim.intensity = 1.65; }
    if (!key.castShadow) {
      key.target.position.set(0,0,0);
      key.position.set(100,200,-120);
      fill.target.position.set(0,0,0);
      fill.position.set(-120,65,100);
      rim.target.position.set(0,0,0);
      rim.position.set(-60,80,-100);
    }
    orbit.update();
    fit();
  }

  const ray = new THREE.Raycaster();
  let press;
  canvas.addEventListener('pointerdown', (event) => {
    if (event.isPrimary && event.button === 0) press = [event.clientX, event.clientY];
  });
  canvas.addEventListener('pointercancel', () => { press = null; });
  canvas.addEventListener('pointerup', (event) => {
    if (!event.isPrimary) return;
    const start = press;
    press = null;
    if (selected || !start || Math.hypot(event.clientX - start[0], event.clientY - start[1]) > 5) return;
    const bounds = canvas.getBoundingClientRect();
    const pointer = new THREE.Vector2(
      (event.clientX - bounds.left) / bounds.width * 2 - 1,
      1 - (event.clientY - bounds.top) / bounds.height * 2,
    );
    ray.setFromCamera(pointer, camera);
    const mesh = ray.intersectObjects(pickables, false)[0]?.object;
    if (mesh) pickModule?.(mesh.userData.id);
  });

  canvas.addEventListener('webglcontextlost', (event) => {
    event.preventDefault();
    lost = true;
    onGraphicsChange(false);
  });
  canvas.addEventListener('webglcontextrestored', () => {
    lost = false;
    fit();
    onGraphicsChange(true);
  });

  const vertex = new THREE.Vector3();
  const project = point => {
    vertex.fromArray(point).project(camera);
    return [(vertex.x+1)*240,(1-vertex.y)*140];
  };
  let lastFrame = 0;
  renderer.setAnimationLoop((now) => {
    if (lost || document.hidden) return;
    if (lastWidth !== canvas.clientWidth || lastHeight !== canvas.clientHeight) fit();
    orbit.update(Math.min((now - lastFrame) / 1000, 0.1));
    lastFrame = now;
    if (overview.visible) {
      const pending = pickables.find(mesh => !mesh.children.length);
      if (pending) {
        pending.add(new THREE.Mesh(ringHull(pending.userData.data), ringFinish));
        pending.material = hidden;
        dirty = true;
      }
    }
    for (const mesh of pickables) {
      if (!mesh.userData.arrived) continue;
      dirty = true;
      const remaining = reduced.matches ? 0 : Math.max(0,1-(Date.now()-mesh.userData.arrived)/1400);
      mesh.position.y = 12*remaining**2;
      if (!remaining) mesh.userData.arrived = null;
    }
    if (!dirty) return;
    renderer.render(scene, camera);
    if (!selected) onProject?.(project);
    dirty = false;
  });

  setModules(modules);
  return {
    setModules,
    show(id, reveal, rotate, onPick) {
      pickModule = onPick;
      dirty = true;
      if (!initialized || selected !== id || cutaway !== reveal) {
        const moved = !initialized || selected !== id;
        initialized = true;
        selected = id;
        if (moved) viewName = 'exterior';
        cutaway = reveal;
        overview.visible = !id;
        if (selection) {
          scene.remove(selection);
          if (!selection.userData.dock) selection.traverse(part => part.geometry?.dispose());
          selection = null;
        }
        if (id === 'm060') {
          if (!dockCache.has(cutaway)) {
            const model = createDockModel(modules.get(id).data, {cutaway, onTextureReady: () => { dirty = true; }});
            if (!cutaway) dockLamps(model);
            model.userData.dock = true;
            dockCache.set(cutaway, model);
          }
          selection = dockCache.get(cutaway);
          scene.add(selection);
        } else if (id) {
          finishes ??= hullFinishes();
          selection = createHull(modules.get(id).data, finishes, { cutaway });
          scene.add(selection);
        }
        if (moved) aim(id);
      }
      orbit.autoRotate = rotate && !id;
    },
    inspectView(name) {
      if (selected !== 'm060') return;
      viewName = name;
      // Flush any residual drag before restoring a precise inspection pose.
      const damping = orbit.enableDamping;
      orbit.enableDamping = false;
      orbit.update();
      aim(selected);
      orbit.enableDamping = damping;
    },
    tilt(direction) {
      const offset = camera.position.clone().sub(orbit.target);
      const polar = new THREE.Spherical().setFromVector3(offset);
      polar.phi = THREE.MathUtils.clamp(polar.phi + direction * Math.PI / 18, orbit.minPolarAngle, orbit.maxPolarAngle);
      camera.position.copy(orbit.target).add(offset.setFromSpherical(polar));
      orbit.update();
    },
    setRotation(rotate) { orbit.autoRotate = rotate && !selected; },
    turn(direction) {
      const offset = camera.position.clone().sub(orbit.target);
      offset.applyAxisAngle(camera.up, direction * Math.PI / 12);
      camera.position.copy(orbit.target).add(offset);
      orbit.update();
    },
    zoom(factor) {
      dirty = true;
      camera.zoom = THREE.MathUtils.clamp(camera.zoom / factor, orbit.minZoom, orbit.maxZoom);
      camera.updateProjectionMatrix();
      orbit.update();
    },
  };
}
