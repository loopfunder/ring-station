import { buildScenery, pressureLinks, radiatorWings, spindleDetails, tender } from './scenery.js';
import * as THREE from '../vendor/three.mjs';
import { detectBrowserDevice, renderCaps } from './gpu-budget.js';
import { createPieceStreamer, viewFromCamera } from './piece-streamer.js';
import { BERTH_COUNT, berthTransform, berthCamera, dockingProfile, overviewDistance, RING_RADIUS } from './ring-grid.js';
import { declutterPlates, visiblePlate } from './plate-layout.js';
import { createSiteMarkers } from './site-markers.js';
import { earthTextureSize, earthUv, paintEarthRows } from './earth-texture.js';

// Procedural Earth (see earth-texture.js): painted in a worker where the browser allows it,
// otherwise in short slices between frames, then handed to onReady as a mipmapped sRGB texture.
function paintEarthTexture(size, onReady) {
  if (typeof document === 'undefined') return () => {};
  let cancelled = false;
  let worker = null;
  const finish = (data) => {
    if (cancelled) return;
    const c = document.createElement('canvas');
    c.width = size;
    c.height = size;
    const ctx = c.getContext('2d');
    if (!ctx) return;
    ctx.putImageData(new ImageData(new Uint8ClampedArray(data.buffer, data.byteOffset, size * size * 4), size, size), 0, 0);
    const tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.flipY = false;
    tex.wrapS = THREE.ClampToEdgeWrapping;
    tex.wrapT = THREE.ClampToEdgeWrapping;
    onReady(tex);
  };
  const inSlices = () => {
    const data = new Uint8ClampedArray(size * size * 4);
    let row = 0;
    const step = () => {
      if (cancelled) return;
      const t0 = performance.now();
      while (row < size && performance.now() - t0 < 8) {
        const next = Math.min(size, row + 8);
        paintEarthRows(data, size, row, next);
        row = next;
      }
      if (row < size) setTimeout(step, 0);
      else finish(data);
    };
    setTimeout(step, 0);
  };
  try {
    worker = new Worker(new URL('./earth-worker.js', import.meta.url), { type: 'module' });
    worker.onmessage = (e) => { worker.terminate(); worker = null; finish(e.data.data); };
    worker.onerror = (e) => { e.preventDefault?.(); worker?.terminate(); worker = null; inSlices(); };
    worker.postMessage({ size });
  } catch {
    worker = null;
    inSlices();
  }
  return () => { cancelled = true; worker?.terminate(); };
}

function createStarSpriteTexture() {
  if (typeof document === 'undefined') return null;
  const c = document.createElement('canvas');
  c.width = 64;
  c.height = 64;
  const ctx = c.getContext('2d');
  if (!ctx) return null;
  const g = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
  g.addColorStop(0.0, 'rgba(255, 255, 255, 1.0)');
  g.addColorStop(0.22, 'rgba(244, 248, 255, 0.85)');
  g.addColorStop(0.55, 'rgba(205, 224, 255, 0.18)');
  g.addColorStop(1.0, 'rgba(0, 0, 0, 0.0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 64, 64);
  return new THREE.CanvasTexture(c);
}

function buildOrbitalEnvironment(renderer, mode) {
  const pmrem = new THREE.PMREMGenerator(renderer);
  const envScene = new THREE.Scene();

  if (mode === 'studio') {
    envScene.background = new THREE.Color(0x18212d);
    const panels = [
      { pos: [0, 14, 0], rot: [Math.PI / 2, 0, 0], size: [18, 18], rgb: [2.4, 2.45, 2.55] },
      { pos: [14, 5, 10], rot: [0, -Math.PI * 0.65, 0], size: [12, 8], rgb: [2.8, 2.65, 2.4] },
      { pos: [-14, 4, -8], rot: [0, Math.PI * 0.35, 0], size: [14, 8], rgb: [1.5, 1.85, 2.3] },
      { pos: [0, -12, 0], rot: [-Math.PI / 2, 0, 0], size: [22, 22], rgb: [0.42, 0.48, 0.56] },
    ];
    for (const p of panels) {
      const m = new THREE.Mesh(
        new THREE.PlaneGeometry(p.size[0], p.size[1]),
        new THREE.MeshBasicMaterial({ color: new THREE.Color().setRGB(p.rgb[0], p.rgb[1], p.rgb[2]), side: THREE.DoubleSide }),
      );
      m.position.set(...p.pos);
      m.rotation.set(...p.rot);
      envScene.add(m);
    }
  } else {
    // High-contrast orbital reflections: obsidian zenith, blazing solar disc, cobalt-cyan Earthshine below
    envScene.background = new THREE.Color(0x03060c);

    // Warm solar key specular disc + soft corona
    const sunDisc = new THREE.Mesh(
      new THREE.SphereGeometry(2.6, 16, 12),
      new THREE.MeshBasicMaterial({ color: new THREE.Color().setRGB(7.5, 6.6, 5.1) }),
    );
    sunDisc.position.set(16, 12.5, 13.5);
    envScene.add(sunDisc);

    const sunCorona = new THREE.Mesh(
      new THREE.SphereGeometry(5.6, 16, 12),
      new THREE.MeshBasicMaterial({ color: new THREE.Color().setRGB(1.85, 1.55, 1.15), transparent: true, opacity: 0.45 }),
    );
    sunCorona.position.copy(sunDisc.position);
    envScene.add(sunCorona);

    // Curved Earth-albedo bounce hemisphere beneath the ring
    const earthBounceDome = new THREE.Mesh(
      new THREE.SphereGeometry(18, 24, 16),
      new THREE.MeshBasicMaterial({ color: new THREE.Color().setRGB(0.28, 0.62, 1.18), side: THREE.BackSide }),
    );
    earthBounceDome.scale.set(1.2, 0.55, 1.2);
    earthBounceDome.position.set(-2, -13, -4);
    envScene.add(earthBounceDome);

    // Luminous Rayleigh limb ribbon around lower horizon for metallic hull bevel highlights
    const limbStrip = new THREE.Mesh(
      new THREE.TorusGeometry(19, 1.1, 10, 48),
      new THREE.MeshBasicMaterial({ color: new THREE.Color().setRGB(0.65, 1.25, 2.25) }),
    );
    limbStrip.rotation.x = Math.PI / 2;
    limbStrip.position.set(0, -6.5, 0);
    envScene.add(limbStrip);

    // Subtle cool starlight zenith bounce strip
    const starFill = new THREE.Mesh(
      new THREE.PlaneGeometry(24, 10),
      new THREE.MeshBasicMaterial({ color: new THREE.Color().setRGB(0.18, 0.24, 0.36), side: THREE.DoubleSide }),
    );
    starFill.position.set(-10, 14, -12);
    starFill.lookAt(0, 0, 0);
    envScene.add(starFill);
  }

  const rt = pmrem.fromScene(envScene, 0.04);
  envScene.traverse((obj) => {
    if (obj.isMesh) {
      obj.geometry?.dispose();
      obj.material?.dispose();
    }
  });
  pmrem.dispose();
  return rt;
}

function createAtmosphereLimbMaterial(sunDir, { inner = false } = {}) {
  return new THREE.ShaderMaterial({
    uniforms: {
      uSunDir: { value: sunDir.clone().normalize() },
      uInnerColor: { value: new THREE.Color(inner ? 0x67c0ff : 0x3b8ff0) },
      uOuterColor: { value: new THREE.Color(inner ? 0x1e60b8 : 0x174494) },
      uInner: { value: inner },
      uPower: { value: inner ? 3.8 : 3.2 },
      uIntensity: { value: inner ? .59 : .72 },
    },
    vertexShader: `
      varying vec3 vWorldNormal;
      varying vec3 vViewDir;
      void main() {
        vec4 worldPos = modelMatrix * vec4(position, 1.0);
        vWorldNormal = normalize(mat3(modelMatrix) * normal);
        vViewDir = normalize(cameraPosition - worldPos.xyz);
        gl_Position = projectionMatrix * viewMatrix * worldPos;
      }
    `,
    fragmentShader: `
      uniform vec3 uSunDir;
      uniform vec3 uInnerColor;
      uniform vec3 uOuterColor;
      uniform bool uInner;
      uniform float uPower;
      uniform float uIntensity;
      varying vec3 vWorldNormal;
      varying vec3 vViewDir;
      void main() {
        vec3 n = normalize(vWorldNormal);
        vec3 v = normalize(vViewDir);
        float ndv = abs(dot(n, v));
        // The far shell has its lowest density at the outer tangent.
        float thickness = uInner ? 1.0 - ndv : ndv / .2718;
        float fresnel = pow(clamp(thickness, 0.0, 1.0), uPower);
        float sunTerm = smoothstep(-0.32, 0.55, dot(n, uSunDir));
        vec3 col = mix(uOuterColor, uInnerColor, fresnel);
        float alpha = fresnel * (0.24 + 0.76 * sunTerm) * uIntensity;
        gl_FragColor = vec4(col * (0.65 + 0.85 * sunTerm), clamp(alpha, 0.0, 0.92));
        #include <colorspace_fragment>
      }
    `,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: inner ? THREE.FrontSide : THREE.BackSide,
  });
}

export function createRingViewer({ container, plateLayer, onSelect, onFlyChange }) {
  const scene = new THREE.Scene();
  const shuttle = tender();
  shuttle.rotation.y = .172;
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  scene.add(buildScenery(), shuttle);
  scene.background = new THREE.Color(0x03060c);

  const camera = new THREE.PerspectiveCamera(42, 16 / 9, 0.5, 5200);
  const caps = renderCaps(detectBrowserDevice());
  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(caps.pixelRatio);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.08;
  container.appendChild(renderer.domElement);

  const orbitalEnvRT = buildOrbitalEnvironment(renderer, 'orbital');
  const studioEnvRT = buildOrbitalEnvironment(renderer, 'studio');
  scene.environment = orbitalEnvRT.texture;
  scene.environmentIntensity = 0.95;

  // Calibrated warm solar key + cool Earth-albedo rim + subtle deep-space fill
  const hemi = new THREE.HemisphereLight(0xbcd9ff, 0x10233a, 0.42);
  scene.add(hemi);
  const fill = new THREE.DirectionalLight(0xf2f6ff, .85);
  scene.add(fill, fill.target);

  const sun = new THREE.DirectionalLight(0xfff1d6, 2.85);
  sun.position.set(290, 225, 245);
  sun.castShadow = true;
  sun.shadow.mapSize.set(caps.shadowMapSize, caps.shadowMapSize);
  if (!caps.softShadows) sun.shadow.radius = 1;
  sun.shadow.camera.near = 40;
  sun.shadow.camera.far = 1100;
  sun.shadow.camera.left = -280;
  sun.shadow.camera.right = 280;
  sun.shadow.camera.top = 280;
  sun.shadow.camera.bottom = -280;
  sun.shadow.bias = -0.00035;
  sun.shadow.normalBias = 0.04;
  scene.add(sun);

  const earthRim = new THREE.DirectionalLight(0x4b96eb, 1.15);
  earthRim.position.set(-150, -260, -210);
  scene.add(earthRim);

  const backRim = new THREE.DirectionalLight(0x8ec2f8, 0.48);
  backRim.position.set(-220, 120, -340);
  scene.add(backRim);

  // Subtle deep-space backdrop dome (very subtle indigo-obsidian gradient, never washed out)
  const spaceBackdrop = new THREE.Mesh(
    new THREE.SphereGeometry(3200, 32, 24),
    new THREE.ShaderMaterial({
      uniforms: {
        uTopColor: { value: new THREE.Color(0x02040a) },
        uMidColor: { value: new THREE.Color(0x050a14) },
        uLowColor: { value: new THREE.Color(0x091628) },
      },
      vertexShader: `
        varying vec3 vDir;
        void main() {
          vDir = normalize(position);
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        uniform vec3 uTopColor;
        uniform vec3 uMidColor;
        uniform vec3 uLowColor;
        varying vec3 vDir;
        void main() {
          float y = vDir.y;
          vec3 col = y >= 0.0
            ? mix(uMidColor, uTopColor, smoothstep(0.0, 0.7, y))
            : mix(uMidColor, uLowColor, smoothstep(0.0, 0.85, -y));
          gl_FragColor = vec4(col, 1.0);
          #include <colorspace_fragment>
        }
      `,
      side: THREE.BackSide,
      depthWrite: false,
    }),
  );
  spaceBackdrop.position.set(0, 0, -RING_RADIUS);
  scene.add(spaceBackdrop);

  // Crisp multi-magnitude pinpoint starfield + faint galactic band
  const starTex = createStarSpriteTexture();
  const starCount = 2800;
  const starPos = new Float32Array(starCount * 3);
  const starCol = new Float32Array(starCount * 3);
  const starPalette = [
    [0.97, 0.98, 1.0],
    [0.80, 0.89, 1.0],
    [1.0, 0.93, 0.80],
    [0.74, 0.83, 0.96],
    [1.0, 0.88, 0.72],
  ];
  // Draw independent samples over the full sphere with a repeatable seed.
  let seed = 48907;
  const random = () => {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  for (let i = 0; i < starCount; i++) {
    const u = random();
    const v = random();
    const theta = u * Math.PI * 2;
    let phi = Math.acos(2 * v - 1);
    // Concentrate ~22% of faint stars along a tilted galactic dust band
    if (i % 5 === 0) {
      const bandTilt = 0.55 * Math.sin(theta + 0.8);
      const spread = (random() - .5) * .24;
      phi = Math.PI * 0.5 + bandTilt + spread;
    }
    const rad = 1950 + (i % 9) * 115;
    starPos[i * 3] = rad * Math.sin(phi) * Math.cos(theta);
    starPos[i * 3 + 1] = rad * Math.cos(phi);
    starPos[i * 3 + 2] = -RING_RADIUS + rad * Math.sin(phi) * Math.sin(theta);
    const tint = starPalette[i % starPalette.length];
    const mag = i % 17 === 0 ? 1.0 : 0.36 + ((i * 13) % 11) * 0.058;
    starCol[i * 3] = tint[0] * mag;
    starCol[i * 3 + 1] = tint[1] * mag;
    starCol[i * 3 + 2] = tint[2] * mag;
  }
  const starGeo = new THREE.BufferGeometry();
  starGeo.setAttribute('position', new THREE.BufferAttribute(starPos, 3));
  starGeo.setAttribute('color', new THREE.BufferAttribute(starCol, 3));
  const stars = new THREE.Points(
    starGeo,
    new THREE.PointsMaterial({
      size: 16,
      map: starTex,
      vertexColors: true,
      transparent: true,
      opacity: .64,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    }),
  );
  scene.add(stars);

  // Curved Earth-horizon limb + layered Rayleigh atmospheric scattering glow below the orbital plane
  const earthGroup = new THREE.Group();
  earthGroup.position.set(-140, -1190, -RING_RADIUS - 250);
  // The texture covers the cap that faces the ring (see earth-texture.js), so the sphere gets
  // matching UVs.
  const earthGeo = new THREE.SphereGeometry(920, 96, 64);
  const earthPos = earthGeo.getAttribute('position');
  const earthUvAttr = earthGeo.getAttribute('uv');
  for (let i = 0; i < earthPos.count; i++) {
    const [u, v] = earthUv(earthPos.getX(i), earthPos.getY(i), earthPos.getZ(i));
    earthUvAttr.setXY(i, u, v);
  }
  earthUvAttr.needsUpdate = true;
  const earthMat = new THREE.MeshStandardMaterial({
    color: 0x103c6e,
    roughness: 0.82,
    metalness: 0.05,
    envMapIntensity: 0.35,
  });
  const earthMesh = new THREE.Mesh(earthGeo, earthMat);
  // Point the textured cap at the station; the planet then spins about that same axis.
  const earthPivot = new THREE.Group();
  earthPivot.quaternion.setFromUnitVectors(
    new THREE.Vector3(0, 1, 0),
    earthGroup.position.clone().negate().normalize(),
  );
  earthPivot.add(earthMesh);
  earthGroup.add(earthPivot);
  paintEarthTexture(
    earthTextureSize({ tier: caps.tier, maxTextureSize: renderer.capabilities.maxTextureSize }),
    (tex) => {
      tex.anisotropy = Math.min(renderer.capabilities.getMaxAnisotropy(), caps.tier === 'desktop' ? 8 : 4);
      earthMat.map = tex;
      earthMat.color.setHex(0xa3c1ec);
      earthMat.needsUpdate = true;
    },
  );

  const sunDir = sun.position.clone().normalize();
  const innerLimb = new THREE.Mesh(
    new THREE.SphereGeometry(924, 96, 64),
    createAtmosphereLimbMaterial(sunDir, { inner: true }),
  );
  earthGroup.add(innerLimb);

  const outerAtmoHalo = new THREE.Mesh(
    new THREE.SphereGeometry(956, 96, 64),
    createAtmosphereLimbMaterial(sunDir, { inner: false }),
  );
  earthGroup.add(outerAtmoHalo);
  scene.add(earthGroup);

  // Structural megastructure materials (brushed titanium, dark carbon truss, copper-gold radiators, warm interior glow)
  const hullMat = new THREE.MeshStandardMaterial({ color: 0x626f7d, metalness: 0.78, roughness: 0.28, envMapIntensity: 1.2 });
  const darkTrussMat = new THREE.MeshStandardMaterial({ color: 0x2c3642, metalness: 0.82, roughness: 0.38, envMapIntensity: 1.0 });
  const accentMat = new THREE.MeshStandardMaterial({ color: 0x9aa7b5, metalness: 0.86, roughness: 0.22, envMapIntensity: 1.35 });
  const radiatorMat = new THREE.MeshStandardMaterial({
    color: 0xa8743a,
    metalness: 0.88,
    roughness: 0.24,
    emissive: 0x2a1606,
    emissiveIntensity: 0.28,
    envMapIntensity: 1.3,
  });
  const warmGlowMat = new THREE.MeshStandardMaterial({ color: 0xffd592, emissive: 0xe69f38, emissiveIntensity: 1.3, roughness: 0.28 });
  const navCyanMat = new THREE.MeshStandardMaterial({ color: 0x7dd3fc, emissive: 0x38bdf8, emissiveIntensity: 1.25, roughness: 0.22 });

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
  const radiatorGroup = radiatorWings(radiatorMat, darkTrussMat, accentMat, navCyanMat);
  radiatorGroup.position.y = 44;
  hubGroup.add(radiatorGroup);

  // The inboard radius is 222.4 m. Stop inside its chord, clear of the modules.
  const spokeLen = RING_RADIUS - 18;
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
  hubGroup.add(spindleDetails());
  scene.add(hubGroup);

  // Keep sightlines open through the mating flanges. The supporting chords
  // sit below the deepest accepted module, with the amber guide between them.
  const ringCenterZ = -RING_RADIUS;
  for (const [r, tubeR, y, mat] of [
    [RING_RADIUS - 7.6, 1.15, -3.4, hullMat],
    [RING_RADIUS + 7.6, 1.15, -3.4, hullMat],
    [RING_RADIUS, 1.9, -4.4, darkTrussMat],
    [RING_RADIUS - 7.8, .22, -.85, accentMat],
    [RING_RADIUS + 7.8, .22, -.85, accentMat],
    [RING_RADIUS, .35, -3.2, warmGlowMat],
  ]) {
    const torus = new THREE.Mesh(new THREE.TorusGeometry(r, tubeR, 10, 240), mat);
    torus.rotation.x = Math.PI / 2;
    torus.position.set(0, y, ringCenterZ);
    scene.add(torus);
  }

  const profiles = new Map();
  const bayGeo = new THREE.BoxGeometry(24.2, 1, 14.4);
  const openMat = new THREE.MeshStandardMaterial({ color: 0x26313e, metalness: .65, roughness: .5, envMapIntensity: .9 });
  const builtMat = new THREE.MeshStandardMaterial({ color: 0x4b5e75, metalness: .76, roughness: .32, envMapIntensity: 1.15 });
  const bayMeshes = new Map();
  for (let n = 1; n <= BERTH_COUNT; n++) {
    const id = `m${String(n).padStart(3, '0')}`;
    const tf = berthTransform(id);
    const profile = dockingProfile();
    const pad = new THREE.Mesh(bayGeo, openMat);
    pad.position.set(tf.x, profile.padY, tf.z);
    pad.scale.y = profile.padHeight;
    pad.rotation.y = tf.rotY;
    pad.receiveShadow = true;
    pad.userData = { id, kind: 'bay' };
    scene.add(pad);
    bayMeshes.set(id, pad);
    profiles.set(id, profile);
  }

  const moduleGroups = new Map();
  let links = null;
  const plates = new Map();
  let focusedId = null;
  let fitSelection = false;

  // Docked modules stream in and out of GPU memory by distance; far ones show a plain hull block.
  const streamer = createPieceStreamer({
    caps: { ...caps, maxAnisotropy: Math.min(caps.maxAnisotropy, renderer.capabilities.getMaxAnisotropy()) },
    proxyColor: 0x56657a,
    onModel(id, model) {
      model.traverse((obj) => {
        if (obj.isMesh) {
          obj.castShadow = true;
          obj.receiveShadow = true;
        }
      });
    },
  });
  if (typeof window !== 'undefined') window.__gpuBudget = () => streamer.stats();
  let studioMode = false;
  let flyMode = false;
  let flyAngle = 0.0;
  let lastFrameMs = performance.now();

  function setFlyMode(next) {
    const val = Boolean(next);
    if (flyMode === val) return flyMode;
    if (flyMode) {
      // Convert the actual flight pose to orbit coordinates so Stop and
      // the first drag continue right here, even partway into the approach.
      target.copy(smoothLookAt);
      const offset = camera.position.clone().sub(target);
      sphRadius = Math.max(1, offset.length());
      sphTheta = Math.atan2(offset.x, offset.z);
      sphPhi = Math.acos(THREE.MathUtils.clamp(offset.y / sphRadius, -1, 1));
    }
    flyMode = val;
    if (flyMode) {
      streamer.setPinned([]);
      overviewMode = false;
      fitSelection = false;
      // Begin smoothly along the hero/current arc
      const curAngle = Math.atan2(target.x, target.z - ringCenterZ);
      flyAngle = Number.isFinite(curAngle) ? curAngle - 0.14 : 0;
    }
    onFlyChange?.(flyMode);
    return flyMode;
  }

  // Orbital overview framing the full megastructure & curved Earth horizon
  const MAX_ORBIT_RADIUS = 1600;
  const overviewRadius = () => Math.min(MAX_ORBIT_RADIUS, overviewDistance(camera.aspect, camera.fov, 1.04));
  const target = new THREE.Vector3(0, -10, -RING_RADIUS);
  let overviewMode = true;
  let sphRadius = 365;
  let sphTheta = 0.62;
  let sphPhi = 1.04;
  const smoothLookAt = target.clone();
  const desiredCamPos = new THREE.Vector3();
  const desiredLookAt = new THREE.Vector3();

  function computeOrbitCamera(outPos, outLook) {
    outPos.set(
      target.x + sphRadius * Math.sin(sphPhi) * Math.sin(sphTheta),
      target.y + sphRadius * Math.cos(sphPhi),
      target.z + sphRadius * Math.sin(sphPhi) * Math.cos(sphTheta),
    );
    outLook.copy(target);
  }

  computeOrbitCamera(camera.position, smoothLookAt);
  camera.lookAt(smoothLookAt);

  function applyCamera(dt) {
    if (flyMode) {
      const lookAhead = flyAngle + 0.19;
      const rCam = RING_RADIUS - 14.5;
      const rLook = RING_RADIUS + 2.0;
      const bobY = 14.5 + Math.sin(flyAngle * 3.0) * 1.4;
      desiredCamPos.set(
        Math.sin(flyAngle) * rCam,
        bobY,
        ringCenterZ + Math.cos(flyAngle) * rCam,
      );
      desiredLookAt.set(
        Math.sin(lookAhead) * rLook,
        4.2,
        ringCenterZ + Math.cos(lookAhead) * rLook,
      );
      const alpha = 1 - Math.exp(-Math.min(0.1, dt) * 4.5);
      camera.position.lerp(desiredCamPos, alpha);
      smoothLookAt.lerp(desiredLookAt, alpha);
      camera.lookAt(smoothLookAt);
      return;
    }
    computeOrbitCamera(desiredCamPos, desiredLookAt);
    camera.position.copy(desiredCamPos);
    smoothLookAt.copy(desiredLookAt);
    camera.lookAt(smoothLookAt);
  }

  function resize() {
    const w = container.clientWidth || 800;
    const h = container.clientHeight || 520;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h, false);
    if (overviewMode) sphRadius = overviewRadius();
    else if (fitSelection && focusedId) {
      sphRadius = berthCamera(profiles.get(focusedId), camera.aspect, camera.fov).distance;
    }
    for (const info of plates.values()) info.size = null;
  }
  resize();
  if (typeof ResizeObserver === 'function') new ResizeObserver(resize).observe(container);
  else window.addEventListener('resize', resize);

  const canvas = renderer.domElement;
  canvas.tabIndex = 0;
  canvas.setAttribute('aria-label', '3D ring. Drag or use arrow keys to orbit. Use plus and minus to zoom. Home reframes the selection.');
  let drag = null;

  function zoom(factor) {
    setFlyMode(false);
    overviewMode = false;
    fitSelection = false;
    sphRadius = THREE.MathUtils.clamp(sphRadius * factor, 23, MAX_ORBIT_RADIUS);
  }

  function turn(dx, dy) {
    setFlyMode(false);
    overviewMode = false;
    fitSelection = false;
    sphTheta -= dx;
    sphPhi = THREE.MathUtils.clamp(sphPhi - dy, .18, Math.PI * .48);
  }

  const picker = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  function pick(e) {
    const rect = canvas.getBoundingClientRect();
    pointer.set(2 * (e.clientX - rect.left) / rect.width - 1, 1 - 2 * (e.clientY - rect.top) / rect.height);
    picker.setFromCamera(pointer, camera);
    const visible = [...moduleGroups.values()].filter((g) => g.visible);
    const [hit] = picker.intersectObjects(visible, true);
    let parent = hit?.object;
    while (parent && !parent.userData.berthId) parent = parent.parent;
    if (parent) onSelect?.(parent.userData.berthId);
  }

  canvas.addEventListener('pointerdown', (event) => {
    if (!event.isPrimary || event.button !== 0) return;
    drag = { id: event.pointerId, x: event.clientX, y: event.clientY, moved: false };
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener('pointermove', (event) => {
    if (drag?.id !== event.pointerId) return;
    const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
    if (!drag.moved && Math.hypot(dx, dy) < 4) return;
    drag.moved = true;
    turn(dx * .0055, dy * .0048);
    drag.x = event.clientX;
    drag.y = event.clientY;
  });
  canvas.addEventListener('pointerup', (event) => {
    if (drag?.id !== event.pointerId) return;
    if (!drag.moved) pick(event);
    drag = null;
  });
  canvas.addEventListener('lostpointercapture', () => { drag = null; });
  canvas.addEventListener('wheel', (event) => {
    if (event.ctrlKey || event.metaKey) return;
    event.preventDefault();
    zoom(Math.exp(THREE.MathUtils.clamp(event.deltaY * .0012, -1, 1)));
  }, { passive: false });
  canvas.addEventListener('keydown', (event) => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    switch (event.key) {
      case 'ArrowLeft': turn(.14, 0); break;
      case 'ArrowRight': turn(-.14, 0); break;
      case 'ArrowUp': turn(0, .10); break;
      case 'ArrowDown': turn(0, -.10); break;
      case '+': case '=': zoom(.82); break;
      case '-': zoom(1 / .82); break;
      case 'Home': if (focusedId) onSelect?.(focusedId); else return; break;
      default: return;
    }
    event.preventDefault();
  });

  const plateProj = new THREE.Vector3();
  function updatePlates() {
    if (!plateLayer) return;
    const w = container.clientWidth || 800;
    const h = container.clientHeight || 520;
    const shown = [];
    for (const [id, info] of plates.entries()) {
      const p = plateProj.copy(info.pos).project(camera);
      const visible = info.group.visible && p.z >= -1 && p.z <= 1;
      if (!visible) { info.el.style.display = 'none'; continue; }
      const compact = !fitSelection && !flyMode && sphRadius > 185;
      if (info.compact !== compact) {
        info.el.classList.toggle('is-compact', compact);
        info.compact = compact;
        info.size = null;
      }
      if (!info.size) {
        info.el.style.display = '';
        info.size = [info.el.offsetWidth || 160, info.el.offsetHeight || 40];
      }
      info.x = Math.round((p.x * 0.5 + 0.5) * w);
      info.y = Math.round((-p.y * 0.5 + 0.5) * h);
      const pinned = id === focusedId && !flyMode;
      // Reserve the upper margin for the focused maker. Neighbouring
      // plates stay anchored to their own geometry.
      if (pinned && fitSelection) info.y = info.size[1] + 12;
      else if (compact) info.y -= 10;
      const label = visiblePlate({
        id, x: info.x, y: info.y, w: info.size[0], h: info.size[1], depth: p.z, pinned,
      }, w, h);
      if (!label) { info.el.style.display = 'none'; continue; }
      info.el.classList.toggle('is-current', pinned);
      shown.push(label);
    }
    const keep = declutterPlates(shown);
    for (const s of shown) {
      const info = plates.get(s.id);
      const on = keep.has(s.id);
      info.el.style.display = on ? '' : 'none';
      if (on) info.el.style.transform = `translate(${s.x}px, ${s.y}px) translate(-50%, -100%)`;
    }
  }

  // Live Construction Site: pulsing amber orbital docking gantry on claimed sectors
  const gantryGroups = new Map();
  const gantryMat = new THREE.MeshStandardMaterial({ color: 0xf59e0b, emissive: 0xd97706, emissiveIntensity: 0.9, roughness: 0.35 });
  // Gantries share their geometry, so removing one never leaves GPU memory behind.
  const markers = createSiteMarkers();
  function applyLightingMode(isStudio) {
    studioMode = Boolean(isStudio);
    if (studioMode) {
      scene.background.setHex(0x161f2b);
      scene.environment = studioEnvRT.texture;
      scene.environmentIntensity = 0.85;
      spaceBackdrop.visible = false;
      stars.visible = false;
      earthGroup.visible = false;
      hemi.color.setHex(0xeaf2fc);
      hemi.groundColor.setHex(0x3a4654);
      hemi.intensity = 1.05;
      sun.color.setHex(0xfffaf0);
      sun.intensity = 2.05;
      earthRim.color.setHex(0xb8d4f2);
      earthRim.intensity = 0.65;
      backRim.intensity = 0.75;
      renderer.toneMappingExposure = 1.02;
    } else {
      scene.background.setHex(0x03060c);
      scene.environment = orbitalEnvRT.texture;
      scene.environmentIntensity = 0.95;
      spaceBackdrop.visible = true;
      stars.visible = true;
      earthGroup.visible = true;
      hemi.color.setHex(0xbcd9ff);
      hemi.groundColor.setHex(0x10233a);
      hemi.intensity = 0.42;
      sun.color.setHex(0xfff1d6);
      sun.intensity = 2.85;
      earthRim.color.setHex(0x4b96eb);
      earthRim.intensity = 1.15;
      backRim.intensity = 0.48;
      renderer.toneMappingExposure = 1.08;
    }
  }

  let onScreen = true;
  if (typeof IntersectionObserver === 'function') {
    const observer = new IntersectionObserver(([entry]) => {
      onScreen = entry.isIntersecting;
    }, { rootMargin: '220px' });
    observer.observe(container);
  }

  function animate(now) {
    requestAnimationFrame(animate);
    if (!onScreen || document.hidden) { lastFrameMs = now; return; }
    const dt = Math.min(0.05, Math.max(0.001, (now - lastFrameMs) * 0.001));
    lastFrameMs = now;
    const tSec = reducedMotion.matches ? 0 : now * .001;
    if (!reducedMotion.matches) {
      shuttle.rotation.y += dt * .021;
      radiatorGroup.rotation.y += dt * .06;
      earthMesh.rotation.y += dt * .004;
    }
    if (flyMode) flyAngle = (flyAngle + dt * 0.075) % (Math.PI * 2);
    applyCamera(dt);
    fill.position.copy(camera.position);
    fill.target.position.copy(smoothLookAt);
    fill.intensity = studioMode ? .32 : overviewMode ? .25 : .85;
    for (const g of gantryGroups.values()) {
      g.userData.beacon.rotation.y = tSec * 1.8;
      const s = 0.8 + 0.35 * Math.sin(tSec * 4.0);
      g.userData.beacon.scale.set(s, s, s);
    }
    streamer.update(viewFromCamera(camera, flyMode ? desiredLookAt : target));
    renderer.render(scene, camera);
    updatePlates();
  }
  requestAnimationFrame(animate);

  return {
    async loadModules(items) {
      for (const item of items) {
        if (!item.built || !item.part?.gltfUrl || moduleGroups.has(item.id)) continue;
        const bay = bayMeshes.get(item.id);
        const profile = dockingProfile(item.geometry?.bounds);
        profiles.set(item.id, profile);
        if (bay) {
          bay.material = builtMat;
          bay.position.y = profile.padY;
          bay.scale.y = profile.padHeight;
        }
        const tf = berthTransform(item.id);
        const holder = new THREE.Group();
        holder.userData.berthId = item.id;
        holder.position.set(tf.x, 0, tf.z);
        holder.rotation.y = tf.rotY;
        scene.add(holder);
        moduleGroups.set(item.id, holder);
        const center = new THREE.Vector3(...profile.center)
          .applyAxisAngle(new THREE.Vector3(0, 1, 0), tf.rotY).add(holder.position);
        streamer.add({
          id: item.id,
          url: item.part.gltfUrl,
          holder,
          center: center.toArray(),
          radius: Math.hypot(...profile.half),
          proxySize: profile.half.map((v) => v * 2),
          proxyCenter: profile.center,
        });

        const plate = document.createElement('button');
        plate.type = 'button';
        plate.className = 'plate';
        plate.dataset.berthId = item.id;
        const b = document.createElement('strong');
        b.textContent = `${item.id.toUpperCase()} · ${item.part.title}`;
        const s = document.createElement('span');
        s.textContent = `by ${item.builder || '~ring-seed'}`;
        plate.title = b.textContent + ' ' + s.textContent;
        plate.setAttribute('aria-label', plate.title);
        plate.append(b, s);
        plate.addEventListener('click', () => onSelect?.(item.id));
        plateLayer.appendChild(plate);
        const pos = center.clone();
        pos.y += profile.half[1] + 1.6;
        plates.set(item.id, { el: plate, group: holder, pos });
      }
      links ??= pressureLinks(items);
      scene.add(links.root);
      streamer.update(viewFromCamera(camera, target), { force: true });
      await streamer.settle();
    },
    focusBerth(id) {
      setFlyMode(false);
      overviewMode = false;
      focusedId = id;
      streamer.setPinned(moduleGroups.has(id) ? [id] : []);
      const tf = berthTransform(id);
      fitSelection = true;
      const profile = profiles.get(id) ?? dockingProfile();
      const pose = berthCamera(profile, camera.aspect, camera.fov);
      target.set(...profile.center).applyAxisAngle(new THREE.Vector3(0, 1, 0), tf.rotY)
        .add(new THREE.Vector3(tf.x, 0, tf.z));
      sphRadius = pose.distance;
      sphTheta = tf.rotY + pose.theta;
      sphPhi = pose.polar;
    },
    focusOverview() {
      setFlyMode(false);
      streamer.setPinned([]);
      fitSelection = false;
      overviewMode = true;
      focusedId = null;
      target.set(0, -10, -RING_RADIUS);
      sphRadius = overviewRadius();
      sphTheta = 0.62;
      sphPhi = 1.04;
    },
    toggleSky() {
      applyLightingMode(!studioMode);
      return studioMode;
    },
    toggleFly() {
      return setFlyMode(!flyMode);
    },
    setFlyMode,
    zoom,
    setVisibleIds(idSet) {
      links?.setVisibleIds(idSet);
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
        const deck = profiles.get(id) ?? dockingProfile();
        const g = markers.gantry(tf, gantryMat, deck.padY + deck.padHeight / 2);
        scene.add(g);
        gantryGroups.set(id, g);
      }
    },
  };
}
