import * as THREE from '../vendor/three.mjs';
import { loadEmbeddedGltf } from './gltf-loader.js';
import { BERTH_COUNT, berthTransform, RING_RADIUS } from './ring-grid.js';

function createEarthTexture() {
  if (typeof document === 'undefined') return null;
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 256;
  const ctx = c.getContext('2d');
  if (!ctx) return null;
  const grad = ctx.createLinearGradient(0, 0, 0, 256);
  grad.addColorStop(0, '#10294a');
  grad.addColorStop(0.25, '#0b3563');
  grad.addColorStop(0.5, '#0c4378');
  grad.addColorStop(0.75, '#0a2d55');
  grad.addColorStop(1, '#102542');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 512, 256);

  // Subtle continental landmasses (realistic muted earth tones, zero neon/pastel)
  ctx.fillStyle = 'rgba(62, 82, 64, 0.55)';
  const blobs = [
    [95, 92, 62, 28], [160, 118, 44, 24], [285, 86, 78, 34],
    [355, 134, 52, 26], [420, 102, 48, 22], [215, 165, 58, 20],
  ];
  for (const [x, y, rx, ry] of blobs) {
    ctx.beginPath();
    ctx.ellipse(x, y, rx, ry, 0.2, 0, Math.PI * 2);
    ctx.fill();
  }

  // Sweeping stratospheric cloud bands
  for (let i = 0; i < 65; i++) {
    const x = ((i * 79) % 512);
    const y = 24 + ((i * 43) % 208);
    const w = 36 + (i % 5) * 22;
    const h = 4 + (i % 4) * 3;
    ctx.fillStyle = `rgba(225, 236, 248, ${0.14 + (i % 5) * 0.06})`;
    ctx.beginPath();
    ctx.ellipse(x, y, w, h, -0.08, 0, Math.PI * 2);
    ctx.fill();
  }
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.ClampToEdgeWrapping;
  return tex;
}

export function createRingViewer({ container, plateLayer, onSelect }) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x04070d);

  const camera = new THREE.PerspectiveCamera(42, 16 / 9, 0.5, 4800);
  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.06;
  container.appendChild(renderer.domElement);

  // Calibrated orbital sunlight + cool Earthshine bounce (zero pastel fog)
  const hemi = new THREE.HemisphereLight(0xdcebff, 0x162840, 0.65);
  scene.add(hemi);
  const sun = new THREE.DirectionalLight(0xfff4e0, 2.35);
  sun.position.set(280, 220, 240);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.bias = -0.0004;
  scene.add(sun);
  const earthBounce = new THREE.DirectionalLight(0x4b8ad1, 0.72);
  earthBounce.position.set(-140, -240, -180);
  scene.add(earthBounce);

  // Deep-space multi-magnitude starfield
  const starCount = 2400;
  const starPos = new Float32Array(starCount * 3);
  const starCol = new Float32Array(starCount * 3);
  const starPalette = [
    [0.95, 0.96, 1.0],
    [0.82, 0.89, 1.0],
    [1.0, 0.93, 0.82],
    [0.75, 0.82, 0.92],
  ];
  for (let i = 0; i < starCount; i++) {
    const u = ((i * 16807) % 2147483647) / 2147483647;
    const v = (((i + 37) * 48271) % 2147483647) / 2147483647;
    const theta = u * Math.PI * 2;
    const phi = Math.acos(2 * v - 1);
    const rad = 1850 + (i % 7) * 140;
    starPos[i * 3] = rad * Math.sin(phi) * Math.cos(theta);
    starPos[i * 3 + 1] = rad * Math.cos(phi);
    starPos[i * 3 + 2] = -RING_RADIUS + rad * Math.sin(phi) * Math.sin(theta);
    const tint = starPalette[i % starPalette.length];
    const br = 0.45 + ((i * 13) % 10) * 0.055;
    starCol[i * 3] = tint[0] * br;
    starCol[i * 3 + 1] = tint[1] * br;
    starCol[i * 3 + 2] = tint[2] * br;
  }
  const starGeo = new THREE.BufferGeometry();
  starGeo.setAttribute('position', new THREE.BufferAttribute(starPos, 3));
  starGeo.setAttribute('color', new THREE.BufferAttribute(starCol, 3));
  const stars = new THREE.Points(starGeo, new THREE.PointsMaterial({ size: 2.2, vertexColors: true, transparent: true, opacity: 0.92 }));
  scene.add(stars);

  // Massive curved Earth limb + Rayleigh blue atmospheric glow below the orbital plane
  const earthGroup = new THREE.Group();
  earthGroup.position.set(-140, -1060, -RING_RADIUS - 260);
  const earthTex = createEarthTexture();
  const earthMesh = new THREE.Mesh(
    new THREE.SphereGeometry(920, 64, 48),
    new THREE.MeshStandardMaterial({
      color: earthTex ? 0xffffff : 0x103c6e,
      map: earthTex,
      roughness: 0.86,
      metalness: 0.04,
    }),
  );
  earthMesh.rotation.z = 0.24;
  earthGroup.add(earthMesh);
  const atmoMesh = new THREE.Mesh(
    new THREE.SphereGeometry(942, 48, 36),
    new THREE.MeshBasicMaterial({
      color: 0x3b8be8,
      transparent: true,
      opacity: 0.14,
      side: THREE.BackSide,
    }),
  );
  earthGroup.add(atmoMesh);
  scene.add(earthGroup);

  // Structural megastructure materials (brushed titanium, dark carbon truss, copper-gold radiators, warm interior glow)
  const hullMat = new THREE.MeshStandardMaterial({ color: 0x5c6773, metalness: 0.72, roughness: 0.34 });
  const darkTrussMat = new THREE.MeshStandardMaterial({ color: 0x2a333d, metalness: 0.78, roughness: 0.42 });
  const accentMat = new THREE.MeshStandardMaterial({ color: 0x8d99a6, metalness: 0.82, roughness: 0.26 });
  const radiatorMat = new THREE.MeshStandardMaterial({ color: 0x9c6b36, metalness: 0.85, roughness: 0.28, emissive: 0x261405, emissiveIntensity: 0.25 });
  const glassBandMat = new THREE.MeshStandardMaterial({ color: 0x7ab4d6, metalness: 0.25, roughness: 0.15, transparent: true, opacity: 0.32 });
  const warmGlowMat = new THREE.MeshStandardMaterial({ color: 0xffd28a, emissive: 0xe69f38, emissiveIntensity: 1.25, roughness: 0.3 });
  const navCyanMat = new THREE.MeshStandardMaterial({ color: 0x7dd3fc, emissive: 0x38bdf8, emissiveIntensity: 1.1, roughness: 0.25 });

  // Central Zero-G Axial Docking Hub & Counter-Rotating Core at (0, 0, -RING_RADIUS)
  const hubGroup = new THREE.Group();
  hubGroup.position.set(0, 0, -RING_RADIUS);

  const hubCore = new THREE.Mesh(new THREE.CylinderGeometry(18, 22, 58, 24), hullMat);
  hubGroup.add(hubCore);
  const hubCollarTop = new THREE.Mesh(new THREE.CylinderGeometry(28, 25, 10, 24), accentMat);
  hubCollarTop.position.y = 18;
  hubGroup.add(hubCollarTop);
  const hubCollarBot = new THREE.Mesh(new THREE.CylinderGeometry(25, 28, 10, 24), accentMat);
  hubCollarBot.position.y = -18;
  hubGroup.add(hubCollarBot);
  const hubBand = new THREE.Mesh(new THREE.TorusGeometry(26.5, 0.9, 10, 48), warmGlowMat);
  hubBand.rotation.x = Math.PI / 2;
  hubGroup.add(hubBand);

  // Dorsal & ventral zero-G docking spires
  const spireTop = new THREE.Mesh(new THREE.CylinderGeometry(2.2, 7.5, 56, 12), darkTrussMat);
  spireTop.position.y = 54;
  hubGroup.add(spireTop);
  const spireBot = new THREE.Mesh(new THREE.CylinderGeometry(7.5, 1.8, 48, 12), darkTrussMat);
  spireBot.position.y = -50;
  hubGroup.add(spireBot);
  const beaconTop = new THREE.Mesh(new THREE.SphereGeometry(2.1, 12, 12), navCyanMat);
  beaconTop.position.y = 83;
  hubGroup.add(beaconTop);

  // 6 counter-rotating copper-gold solar/thermal radiator wings radiating from central spindle
  const radiatorGroup = new THREE.Group();
  radiatorGroup.position.y = 44;
  for (let i = 0; i < 6; i++) {
    const a = (i / 6) * Math.PI * 2;
    const arm = new THREE.Group();
    arm.rotation.y = a;
    const boom = new THREE.Mesh(new THREE.BoxGeometry(1.4, 1.4, 96), darkTrussMat);
    boom.position.z = 54;
    arm.add(boom);
    const panel = new THREE.Mesh(new THREE.BoxGeometry(11.5, 0.35, 76), radiatorMat);
    panel.position.z = 62;
    panel.rotation.z = 0.22;
    arm.add(panel);
    radiatorGroup.add(arm);
  }
  hubGroup.add(radiatorGroup);

  // 6 massive double-chord radial elevator spokes spanning 230m from hub straight into the outer ring
  const spokeLen = RING_RADIUS - 14;
  for (let i = 0; i < 6; i++) {
    const a = (i / 6) * Math.PI * 2;
    const spoke = new THREE.Group();
    spoke.rotation.y = a;
    const tube = new THREE.Mesh(new THREE.CylinderGeometry(2.3, 2.3, spokeLen, 10), hullMat);
    tube.rotation.x = Math.PI / 2;
    tube.position.set(0, -1.6, spokeLen / 2 + 10);
    spoke.add(tube);
    for (const sx of [-4.2, 4.2]) {
      const chord = new THREE.Mesh(new THREE.BoxGeometry(0.9, 1.1, spokeLen), darkTrussMat);
      chord.position.set(sx, -2.4, spokeLen / 2 + 10);
      spoke.add(chord);
    }
    const strip = new THREE.Mesh(new THREE.BoxGeometry(0.45, 0.45, spokeLen - 16), warmGlowMat);
    strip.position.set(0, 0.85, spokeLen / 2 + 10);
    spoke.add(strip);
    hubGroup.add(spoke);
  }
  scene.add(hubGroup);

  // Continuous Double-Chord Orbital Torus Keel, Curved Viewport Canopy Frame & Flanged Docking Bays
  const ringCenterZ = -RING_RADIUS;
  for (const [r, tubeR, y, mat] of [
    [RING_RADIUS - 7.6, 1.15, -2.0, hullMat],
    [RING_RADIUS + 7.6, 1.15, -2.0, hullMat],
    [RING_RADIUS, 1.9, -4.4, darkTrussMat],
    [RING_RADIUS - 7.8, 0.55, 11.2, accentMat],
    [RING_RADIUS + 7.8, 0.55, 11.2, accentMat],
    [RING_RADIUS, 0.35, -2.0, warmGlowMat],
  ]) {
    const torus = new THREE.Mesh(new THREE.TorusGeometry(r, tubeR, 10, 120), mat);
    torus.rotation.x = Math.PI / 2;
    torus.position.set(0, y, ringCenterZ);
    scene.add(torus);
  }

  // Subtle translucent continuous pressurized skyport canopy ribbon along the ring arc
  const canopy = new THREE.Mesh(new THREE.TorusGeometry(RING_RADIUS, 7.6, 12, 120, Math.PI * 2), glassBandMat);
  canopy.rotation.x = Math.PI / 2;
  canopy.scale.set(1, 1, 0.42);
  canopy.position.set(0, 7.2, ringCenterZ);
  scene.add(canopy);

  // 60 interlocking flanged structural docking bays around the full 360-degree torus
  const bayGeo = new THREE.BoxGeometry(23.4, 0.65, 13.8);
  const bulkheadGeo = new THREE.BoxGeometry(0.6, 12.6, 14.4);
  const openMat = new THREE.MeshStandardMaterial({ color: 0x26313e, metalness: 0.62, roughness: 0.54 });
  const builtMat = new THREE.MeshStandardMaterial({ color: 0x45566b, metalness: 0.72, roughness: 0.36 });
  const bayMeshes = new Map();
  for (let n = 1; n <= BERTH_COUNT; n++) {
    const id = `m${String(n).padStart(3, '0')}`;
    const tf = berthTransform(id);
    const pad = new THREE.Mesh(bayGeo, openMat);
    pad.position.set(tf.x, -2.05, tf.z);
    pad.rotation.y = tf.rotY;
    pad.receiveShadow = true;
    pad.userData = { id, kind: 'bay' };
    scene.add(pad);
    bayMeshes.set(id, pad);

    // Structural bulkhead ribs framing each sector's mating flange
    const rib = new THREE.Mesh(bulkheadGeo, darkTrussMat);
    const ribAngle = tf.angle - Math.PI / BERTH_COUNT;
    rib.position.set(Math.sin(ribAngle) * RING_RADIUS, 4.4, ringCenterZ + Math.cos(ribAngle) * RING_RADIUS);
    rib.rotation.y = ribAngle;
    scene.add(rib);
  }

  const moduleGroups = new Map();
  const plates = new Map();
  let studioMode = false;
  let tramMode = false;
  let tramAngle = 0;

  // Cinematic Syd Mead / Elysium orbital overview framing the full megastructure & curved Earth horizon
  let target = new THREE.Vector3(0, -10, -RING_RADIUS * 0.52);
  let sphRadius = 365;
  let sphTheta = 0.62;
  let sphPhi = 1.04;

  function applyCamera() {
    if (tramMode) {
      const lookAhead = tramAngle + 0.16;
      const rCam = RING_RADIUS - 2.0;
      camera.position.set(
        Math.sin(tramAngle) * rCam,
        5.8,
        ringCenterZ + Math.cos(tramAngle) * rCam,
      );
      camera.lookAt(
        Math.sin(lookAhead) * RING_RADIUS,
        4.6,
        ringCenterZ + Math.cos(lookAhead) * RING_RADIUS,
      );
      return;
    }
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
  renderer.domElement.addEventListener('pointerdown', (e) => { dragging = true; tramMode = false; lastX = e.clientX; lastY = e.clientY; });
  window.addEventListener('pointerup', () => { dragging = false; });
  window.addEventListener('pointermove', (e) => {
    if (!dragging) return;
    sphTheta -= (e.clientX - lastX) * 0.0055;
    sphPhi = THREE.MathUtils.clamp(sphPhi - (e.clientY - lastY) * 0.0048, 0.18, Math.PI * 0.48);
    lastX = e.clientX; lastY = e.clientY;
  });
  renderer.domElement.addEventListener('wheel', (e) => {
    e.preventDefault();
    tramMode = false;
    sphRadius = THREE.MathUtils.clamp(sphRadius * (1 + e.deltaY * 0.0012), 26, 760);
  }, { passive: false });

  function updatePlates() {
    if (!plateLayer) return;
    const w = container.clientWidth || 800;
    const h = container.clientHeight || 520;
    for (const [, info] of plates.entries()) {
      const p = info.pos.clone().project(camera);
      const visible = info.group.visible && p.z >= -1 && p.z <= 1;
      info.el.style.display = visible ? 'block' : 'none';
      if (visible) {
        info.el.style.transform = `translate(${Math.round((p.x * 0.5 + 0.5) * w)}px, ${Math.round((-p.y * 0.5 + 0.5) * h)}px) translate(-50%, -100%)`;
      }
    }
  }

  // Tier 1 Live Construction Site: pulsing amber orbital docking gantry on claimed sectors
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
    const tSec = performance.now() * 0.001;
    radiatorGroup.rotation.y = tSec * 0.06;
    earthMesh.rotation.y = tSec * 0.004;
    if (tramMode) tramAngle = (tramAngle + 0.0014) % (Math.PI * 2);
    applyCamera();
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
      tramMode = false;
      const tf = berthTransform(id);
      target.set(tf.x, 4.2, tf.z);
      sphRadius = 48;
      sphTheta = tf.rotY + 0.55;
      sphPhi = 1.04;
    },
    focusOverview() {
      tramMode = false;
      target.set(0, -10, -RING_RADIUS * 0.52);
      sphRadius = 365;
      sphTheta = 0.62;
      sphPhi = 1.04;
    },
    toggleSky() {
      studioMode = !studioMode;
      tramMode = studioMode;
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
