import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { BERTHS, SLICES, LANES, moduleId } from './station.js';
import { meshModule, stationPoint } from './geometry.js';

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

// Trace the four edges of each exposed cell face, omitting triangle diagonals.
function panelLines(mesh, material) {
  const vertices = mesh.geometry.getAttribute('position').array;
  const lines = [];
  for (let face = 0; face < vertices.length; face += 18) {
    for (const corner of [0, 3, 3, 6, 6, 15, 15, 0]) {
      const i = face + corner;
      lines.push(vertices[i], vertices[i + 1], vertices[i + 2]);
    }
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(lines, 3));
  return new THREE.LineSegments(geometry, material);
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

export function startScene(canvas, modules, { onInteract, onGraphicsChange }) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  const scene = new THREE.Scene();
  const camera = new THREE.OrthographicCamera(-200, 200, 200, -200, 0.1, 1600);
  const orbit = new OrbitControls(camera, canvas);
  orbit.enablePan = false;
  orbit.enableDamping = true;
  orbit.minZoom = 0.7;
  orbit.maxZoom = 3.8;
  orbit.autoRotateSpeed = 0.32;
  orbit.minPolarAngle = 0.18;
  orbit.maxPolarAngle = Math.PI - 0.18;
  orbit.addEventListener('start', onInteract);

  scene.add(new THREE.HemisphereLight('#d9efff', '#647aa0', 2));
  const key = new THREE.DirectionalLight('#fff1df', 2.3);
  key.position.set(100, 200, -120);
  scene.add(key);
  const fill = new THREE.DirectionalLight('#8cb8ef', 0.7);
  fill.position.set(-120, 65, 100);
  scene.add(fill);

  const material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.78, metalness: 0.15 });
  material.polygonOffset = true;
  material.polygonOffsetFactor = 1;
  material.polygonOffsetUnits = 1;
  const ink = new THREE.LineBasicMaterial({ color: '#233b34', transparent: true, opacity: .38 });
  const overview = new THREE.Group();
  const pickables = [];
  for (const [id, { data }] of modules) {
    const berth = Number(id.slice(1));
    const mesh = renderMesh(data, material, {
      joinedA: modules.has(moduleId((berth + BERTHS - 2) % BERTHS + 1)),
      joinedB: modules.has(moduleId(berth % BERTHS + 1)),
    });
    overview.add(mesh);
    pickables.push(mesh);
  }
  overview.add(orbitGuide(modules));
  scene.add(overview);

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
    const vertical = (selected ? 10.7 : 174) / Math.min(1, aspect);
    camera.left = -vertical * aspect;
    camera.right = vertical * aspect;
    camera.bottom = -vertical;
    camera.top = vertical;
    camera.updateProjectionMatrix();
  }

  function aim(id) {
    camera.zoom = 1;
    if (id) {
      const berth = Number(id.slice(1));
      const [x, , z] = stationPoint(berth, SLICES / 2, LANES / 2, 0);
      const radial = new THREE.Vector3(x, 0, z).normalize();
      const tangent = new THREE.Vector3(-radial.z, 0, radial.x);
      orbit.target.set(x, 1.7, z);
      camera.position.copy(orbit.target).addScaledVector(radial, 19).addScaledVector(tangent, 10);
      camera.position.y += 24;
    } else {
      orbit.target.set(0, 0, 0);
      camera.position.set(205, 252, 34);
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

  let lastFrame = 0;
  renderer.setAnimationLoop((now) => {
    if (lost) return;
    if (lastWidth !== canvas.clientWidth || lastHeight !== canvas.clientHeight) fit();
    orbit.update(Math.min((now - lastFrame) / 1000, 0.1));
    lastFrame = now;
    renderer.render(scene, camera);
  });

  return {
    show(id, reveal, rotate, onPick) {
      pickModule = onPick;
      if (!initialized || selected !== id || cutaway !== reveal) {
        const moved = !initialized || selected !== id;
        initialized = true;
        selected = id;
        cutaway = reveal;
        overview.visible = !id;
        if (selection) {
          scene.remove(selection);
          selection.traverse((part) => part.geometry.dispose());
          selection = null;
        }
        if (id) {
          selection = renderMesh(modules.get(id).data, material, { cutaway });
          selection.add(panelLines(selection, ink));
          scene.add(selection);
        }
        if (moved) aim(id);
      }
      orbit.autoRotate = rotate && !id;
    },
    setRotation(rotate) { orbit.autoRotate = rotate && !selected; },
    turn(direction) {
      const offset = camera.position.clone().sub(orbit.target);
      offset.applyAxisAngle(camera.up, direction * Math.PI / 12);
      camera.position.copy(orbit.target).add(offset);
      orbit.update();
    },
    zoom(factor) {
      camera.zoom = THREE.MathUtils.clamp(camera.zoom / factor, orbit.minZoom, orbit.maxZoom);
      camera.updateProjectionMatrix();
      orbit.update();
    },
  };
}
