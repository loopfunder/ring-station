import * as THREE from '../vendor/three.mjs';
import { loadEmbeddedGltf } from './gltf-loader.js';
import { BERTH_COUNT, berthTransform, RING_RADIUS } from './ring-grid.js';

export function createRingViewer({ container, plateLayer, onSelect }) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0c1420);

  const camera = new THREE.PerspectiveCamera(40, 16 / 9, 0.5, 2200);
  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.08;
  container.appendChild(renderer.domElement);

  const hemi = new THREE.HemisphereLight(0xdcebff, 0x263242, 0.95);
  scene.add(hemi);
  const sun = new THREE.DirectionalLight(0xfff5e4, 1.9);
  sun.position.set(140, 180, 120);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.bias = -0.0004;
  scene.add(sun);
  const rim = new THREE.DirectionalLight(0x6fb8ff, 0.55);
  rim.position.set(-140, 60, -180);
  scene.add(rim);

  // Structural orbital ring backbone rails (60-segment circle at R = 230m, centered at (0, -1.6, -230))
  const railMat = new THREE.MeshStandardMaterial({ color: 0x3b4858, metalness: 0.72, roughness: 0.36 });
  const segLen = 2 * RING_RADIUS * Math.sin(Math.PI / BERTH_COUNT) + 0.5;
  const railGeo = new THREE.BoxGeometry(segLen, 0.72, 0.72);
  for (let n = 0; n < BERTH_COUNT; n++) {
    const theta = (n / BERTH_COUNT) * Math.PI * 2;
    for (const rOff of [-6.4, 6.4]) {
      const r = RING_RADIUS + rOff;
      const seg = new THREE.Mesh(railGeo, railMat);
      seg.position.set(Math.sin(theta) * r, -1.35, -RING_RADIUS + Math.cos(theta) * r);
      seg.rotation.y = theta;
      scene.add(seg);
    }
  }

  // Subtle open berth structural bay frames for all 60 berths
  const bayGeo = new THREE.BoxGeometry(23.2, 0.32, 11.4);
  const openMat = new THREE.MeshStandardMaterial({ color: 0x253242, metalness: 0.5, roughness: 0.65 });
  const builtMat = new THREE.MeshStandardMaterial({ color: 0x38485b, metalness: 0.6, roughness: 0.45 });
  const bayMeshes = new Map();
  for (let n = 1; n <= BERTH_COUNT; n++) {
    const id = `m${String(n).padStart(3, '0')}`;
    const tf = berthTransform(id);
    const pad = new THREE.Mesh(bayGeo, openMat);
    pad.position.set(tf.x, -1.9, tf.z);
    pad.rotation.y = tf.rotY;
    pad.receiveShadow = true;
    pad.userData = { id, kind: 'bay' };
    scene.add(pad);
    bayMeshes.set(id, pad);
  }

  const moduleGroups = new Map();
  const plates = new Map();
  let itemsList = [];
  let studioMode = false;
  let target = new THREE.Vector3(0, 4, 0);
  let sphRadius = 62;
  let sphTheta = 0.58;
  let sphPhi = 1.08;

  function applyCamera() {
    camera.position.set(
      target.x + sphRadius * Math.sin(sphPhi) * Math.sin(sphTheta),
      target.y + sphRadius * Math.cos(sphPhi),
      target.z + sphRadius * Math.sin(sphPhi) * Math.cos(sphTheta),
    );
    camera.lookAt(target);
  }

  function resize() {
    const w = container.clientWidth || 800;
    const h = container.clientHeight || 520;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h, false);
  }
  resize();
  window.addEventListener('resize', resize);

  let dragging = false, lastX = 0, lastY = 0;
  renderer.domElement.addEventListener('pointerdown', (e) => { dragging = true; lastX = e.clientX; lastY = e.clientY; });
  window.addEventListener('pointerup', () => { dragging = false; });
  window.addEventListener('pointermove', (e) => {
    if (!dragging) return;
    sphTheta -= (e.clientX - lastX) * 0.006;
    sphPhi = THREE.MathUtils.clamp(sphPhi - (e.clientY - lastY) * 0.005, 0.22, Math.PI * 0.47);
    lastX = e.clientX; lastY = e.clientY;
  });
  renderer.domElement.addEventListener('wheel', (e) => {
    e.preventDefault();
    sphRadius = THREE.MathUtils.clamp(sphRadius * (1 + e.deltaY * 0.0012), 20, 460);
  }, { passive: false });

  function updatePlates() {
    if (!plateLayer) return;
    const w = container.clientWidth || 800;
    const h = container.clientHeight || 520;
    for (const [id, info] of plates.entries()) {
      const p = info.pos.clone().project(camera);
      const visible = info.group.visible && p.z >= -1 && p.z <= 1;
      info.el.style.display = visible ? 'block' : 'none';
      if (visible) {
        info.el.style.transform = `translate(${Math.round((p.x * 0.5 + 0.5) * w)}px, ${Math.round((-p.y * 0.5 + 0.5) * h)}px) translate(-50%, -100%)`;
      }
    }
  }

  // Tier 1 Live Construction Site: pulsing amber orbital docking gantry on claimed berths
  const gantryGroups = new Map();
  const gantryMat = new THREE.MeshStandardMaterial({ color: 0xf59e0b, emissive: 0xd97706, emissiveIntensity: 0.9, roughness: 0.35 });
  function makeGantry(tf) {
    const g = new THREE.Group();
    g.position.set(tf.x, 0, tf.z);
    g.rotation.y = tf.rotY;
    for (const sx of [-11.5, 11.5]) {
      for (const sz of [-6.5, 6.5]) {
        const post = new THREE.Mesh(new THREE.BoxGeometry(0.6, 11.5, 0.6), gantryMat);
        post.position.set(sx, 5.75, sz);
        g.add(post);
      }
    }
    const beam = new THREE.Mesh(new THREE.BoxGeometry(23.6, 0.7, 0.7), gantryMat);
    beam.position.set(0, 11.5, 0);
    g.add(beam);
    const beacon = new THREE.Mesh(new THREE.BoxGeometry(1.2, 1.2, 1.2), gantryMat);
    beacon.position.set(0, 13.0, 0);
    g.add(beacon);
    g.userData = { beacon };
    return g;
  }

  function animate() {
    requestAnimationFrame(animate);
    applyCamera();
    const tSec = performance.now() * 0.001;
    for (const g of gantryGroups.values()) {
      g.userData.beacon.rotation.y = tSec * 1.8;
      const s = 0.8 + 0.35 * Math.sin(tSec * 4.0);
      g.userData.beacon.scale.set(s, s, s);
    }
    renderer.render(scene, camera);
    updatePlates();
  }
  animate();

  return {
    async loadModules(items) {
      itemsList = items;
      for (const item of items) {
        if (!item.built || !item.part?.gltfUrl) continue;
        const bay = bayMeshes.get(item.id);
        if (bay) bay.material = builtMat;
        try {
          const res = await fetch(item.part.gltfUrl);
          const gltfJson = await res.json();
          const root = loadEmbeddedGltf(gltfJson);
          const tf = berthTransform(item.id);
          root.position.set(tf.x, 0, tf.z);
          root.rotation.y = tf.rotY;
          root.traverse((obj) => { if (obj.isMesh) { obj.castShadow = true; obj.receiveShadow = true; } });
          scene.add(root);
          moduleGroups.set(item.id, root);

          const plate = document.createElement('button');
          plate.type = 'button';
          plate.className = 'plate';
          const b = document.createElement('strong');
          b.textContent = `${item.id.toUpperCase()} · ${item.part.title}`;
          const s = document.createElement('span');
          s.textContent = `by ${item.builder || '~ring-seed'}`;
          plate.append(b, s);
          plate.addEventListener('click', () => { this.focusBerth(item.id); onSelect?.(item.id); });
          plateLayer.appendChild(plate);
          plates.set(item.id, { el: plate, group: root, pos: new THREE.Vector3(tf.x, (item.geometry?.height_m ?? 8) + 2, tf.z) });
        } catch (err) {
          console.error('Failed to load module', item.id, err);
        }
      }
    },
    focusBerth(id) {
      const tf = berthTransform(id);
      target.set(tf.x, 4.2, tf.z);
      sphRadius = 46;
      sphTheta = tf.rotY + 0.52;
      sphPhi = 1.06;
    },
    focusOverview() {
      target.set(16, 4, -8);
      sphRadius = 118;
      sphTheta = 0.35;
      sphPhi = 1.02;
    },
    toggleSky() {
      studioMode = !studioMode;
      scene.background.setHex(studioMode ? 0xede7dc : 0x0c1420);
      hemi.groundColor.setHex(studioMode ? 0x9b9284 : 0x263242);
      return studioMode;
    },
    setVisibleIds(idSet) {
      for (const [id, g] of moduleGroups.entries()) g.visible = idSet.has(id);
    },
    setLiveConstruction(liveMap) {
      const active = liveMap instanceof Map ? liveMap : new Map();
      for (const [id, g] of gantryGroups.entries()) {
        if (!active.has(id) || moduleGroups.has(id)) { scene.remove(g); gantryGroups.delete(id); }
      }
      for (const id of active.keys()) {
        if (moduleGroups.has(id) || gantryGroups.has(id)) continue;
        const tf = berthTransform(id);
        const g = makeGantry(tf);
        scene.add(g);
        gantryGroups.set(id, g);
      }
    },
  };
}
