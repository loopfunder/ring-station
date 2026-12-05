// Procedural Earth for the orbital backdrop. Pure functions only (no DOM, no Three.js), so the
// look can be unit-tested under node:test.
//
// The planet is only ever seen from the ring, so the texture is not a world map: it is a
// stereographic view of the cap of the globe that faces the station (centred on the mesh's +Y
// axis, reaching EARTH_REACH_DEG from it). The viewer points that axis at the station and spins
// the planet about it, so every texel lands where the camera can look, with no pole pinch and no
// seam. Towards the rim of the cap the surface fades into atmospheric haze, which is all that
// is left to see that close to the horizon.
// Land, oceans and clouds come from 3D noise sampled on the unit sphere, so continents keep
// their shape and size wherever they fall in the projection.

export const EARTH_REACH_DEG = 80;
const HAZE_FROM_DEG = 58;
const REACH_SCALE = 1 / Math.tan(((EARTH_REACH_DEG / 2) * Math.PI) / 180);

// Texture coordinates for a point on (or a direction from the centre of) the Earth mesh.
export function earthUv(x, y, z) {
  const len = Math.hypot(x, y, z) || 1;
  const nx = x / len;
  const ny = y / len;
  const nz = z / len;
  const k = REACH_SCALE / Math.max(1e-6, 1 + ny);
  const clamp = (v) => Math.min(1, Math.max(0, v));
  return [clamp(0.5 + 0.5 * nx * k), clamp(0.5 - 0.5 * nz * k)];
}

// Inverse of earthUv: the unit direction a texel shows.
export function earthDirection(u, v) {
  const a = (2 * u - 1) / REACH_SCALE;
  const b = -(2 * v - 1) / REACH_SCALE;
  const r2 = a * a + b * b;
  const d = 1 + r2;
  return [(2 * a) / d, (1 - r2) / d, (2 * b) / d];
}

// ---- 3D value noise ---------------------------------------------------------------------------
function makeNoise(seed) {
  let s = (seed >>> 0) || 1;
  const rand = () => {
    s ^= s << 13; s >>>= 0;
    s ^= s >>> 17;
    s ^= s << 5; s >>>= 0;
    return s / 4294967296;
  };
  const perm = new Uint8Array(512);
  const p = Array.from({ length: 256 }, (_, i) => i);
  for (let i = 255; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    [p[i], p[j]] = [p[j], p[i]];
  }
  for (let i = 0; i < 512; i++) perm[i] = p[i & 255];
  const values = new Float32Array(256);
  for (let i = 0; i < 256; i++) values[i] = rand() * 2 - 1;
  const fade = (t) => t * t * t * (t * (t * 6 - 15) + 10);
  return function noise(x, y, z) {
    const xi = Math.floor(x);
    const yi = Math.floor(y);
    const zi = Math.floor(z);
    const xf = x - xi;
    const yf = y - yi;
    const zf = z - zi;
    const X = xi & 255;
    const Y = yi & 255;
    const Z = zi & 255;
    const u = fade(xf);
    const v = fade(yf);
    const w = fade(zf);
    const A = perm[X] + Y;
    const B = perm[X + 1] + Y;
    const AA = perm[A] + Z;
    const AB = perm[A + 1] + Z;
    const BA = perm[B] + Z;
    const BB = perm[B + 1] + Z;
    const a0 = values[perm[AA]];
    const a1 = values[perm[BA]];
    const b0 = values[perm[AB]];
    const b1 = values[perm[BB]];
    const c0 = values[perm[AA + 1]];
    const c1 = values[perm[BA + 1]];
    const d0 = values[perm[AB + 1]];
    const d1 = values[perm[BB + 1]];
    const x0 = a0 + (a1 - a0) * u;
    const x1 = b0 + (b1 - b0) * u;
    const x2 = c0 + (c1 - c0) * u;
    const x3 = d0 + (d1 - d0) * u;
    const y0 = x0 + (x1 - x0) * v;
    const y1 = x2 + (x3 - x2) * v;
    return y0 + (y1 - y0) * w;
  };
}

function fbm(noise, x, y, z, octaves) {
  let sum = 0;
  let amp = 0.5;
  let f = 1;
  for (let o = 0; o < octaves; o++) {
    sum += amp * noise(x * f, y * f, z * f);
    f *= 2.03;
    amp *= 0.5;
  }
  return sum;
}

const smooth = (a, b, x) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};
const mix = (a, b, t) => a + (b - a) * t;

// sRGB palette, 0..255
const DEEP = [6, 26, 58];
const OCEAN = [12, 54, 104];
const SHALLOW = [30, 104, 138];
const LOWLAND = [62, 88, 50];
const FOREST = [38, 64, 36];
const DRY = [128, 112, 76];
const DESERT = [182, 156, 110];
const RIDGE = [116, 106, 94];
const ICE = [226, 232, 238];
const CLOUD = [244, 247, 251];
const HAZE = [92, 140, 190];

export const EARTH_LAND_LEVEL = 0.035;

// Paints rows [y0, y1) of a size x size RGBA image. Painting in slices lets a page spread the
// work over several frames.
export function paintEarthRows(data, size, y0, y1, { seed = 7 } = {}) {
  const terrain = makeNoise(seed);
  const detail = makeNoise(seed * 31 + 5);
  const weather = makeNoise(seed * 97 + 11);
  for (let py = y0; py < y1; py++) {
    const v = (py + 0.5) / size;
    for (let px = 0; px < size; px++) {
      const u = (px + 0.5) / size;
      const [nx, ny, nz] = earthDirection(u, v);
      // continents: large shapes, then coast and relief detail
      const base = fbm(terrain, nx * 2.6 + 11.3, ny * 2.6 + 3.1, nz * 2.6 - 7.7, 5);
      const fine = fbm(detail, nx * 14 + 2.2, ny * 14 - 4.4, nz * 14 + 6.6, 3);
      const h = base + fine * 0.12;
      let r;
      let g;
      let b;
      if (h < EARTH_LAND_LEVEL) {
        const depth = smooth(EARTH_LAND_LEVEL, EARTH_LAND_LEVEL - 0.28, h);
        r = mix(mix(SHALLOW[0], OCEAN[0], smooth(0, 0.18, depth)), DEEP[0], smooth(0.25, 1, depth));
        g = mix(mix(SHALLOW[1], OCEAN[1], smooth(0, 0.18, depth)), DEEP[1], smooth(0.25, 1, depth));
        b = mix(mix(SHALLOW[2], OCEAN[2], smooth(0, 0.18, depth)), DEEP[2], smooth(0.25, 1, depth));
      } else {
        const alt = smooth(EARTH_LAND_LEVEL, EARTH_LAND_LEVEL + 0.5, h);
        const dryness = smooth(0.02, 0.32, fbm(detail, nx * 3.4 - 9.1, ny * 3.4 + 1.7, nz * 3.4 + 4.2, 3));
        const green = [mix(LOWLAND[0], FOREST[0], fine + 0.5), mix(LOWLAND[1], FOREST[1], fine + 0.5), mix(LOWLAND[2], FOREST[2], fine + 0.5)];
        const arid = [mix(DRY[0], DESERT[0], dryness), mix(DRY[1], DESERT[1], dryness), mix(DRY[2], DESERT[2], dryness)];
        r = mix(green[0], arid[0], dryness);
        g = mix(green[1], arid[1], dryness);
        b = mix(green[2], arid[2], dryness);
        r = mix(r, RIDGE[0], smooth(0.6, 0.95, alt));
        g = mix(g, RIDGE[1], smooth(0.6, 0.95, alt));
        b = mix(b, RIDGE[2], smooth(0.6, 0.95, alt));
        const snow = smooth(0.96, 1, alt) * 0.7;
        r = mix(r, ICE[0], snow);
        g = mix(g, ICE[1], snow);
        b = mix(b, ICE[2], snow);
        // relief: valleys darker, ridges lighter
        const shade = 0.86 + 0.32 * (fine + 0.5);
        r *= shade;
        g *= shade;
        b *= shade;
      }
      // clouds: warped noise gives swirls and fronts rather than round blobs
      const wx = fbm(weather, nx * 3 + 5.5, ny * 3, nz * 3 - 3.3, 2);
      const wz = fbm(weather, nx * 3 - 8.1, ny * 3 + 2.2, nz * 3 + 1.9, 2);
      const c = fbm(weather, nx * 6 + wx * 1.8, ny * 6 - 1.3, nz * 6 + wz * 1.8, 4);
      const wisp = fbm(detail, nx * 22 + wx * 3, ny * 22, nz * 22 + wz * 3, 2);
      const cover = smooth(0.07, 0.36, c + wisp * 0.22) * 0.9;
      r = mix(r, CLOUD[0], cover);
      g = mix(g, CLOUD[1], cover);
      b = mix(b, CLOUD[2], cover);
      // horizon haze towards the rim of the cap (and past it, where the texture clamps)
      const fromTop = (Math.acos(Math.max(-1, Math.min(1, ny))) * 180) / Math.PI;
      const haze = smooth(HAZE_FROM_DEG, EARTH_REACH_DEG - 2, fromTop) * 0.85;
      r = mix(r, HAZE[0], haze);
      g = mix(g, HAZE[1], haze);
      b = mix(b, HAZE[2], haze);
      const i = (py * size + px) * 4;
      data[i] = r;
      data[i + 1] = g;
      data[i + 2] = b;
      data[i + 3] = 255;
    }
  }
  return data;
}

export function paintEarth(size, options) {
  return paintEarthRows(new Uint8ClampedArray(size * size * 4), size, 0, size, options);
}

// Texture edge for the device: sharp on desktops, lighter on phones, never past the GPU limit.
export function earthTextureSize({ tier = 'desktop', maxTextureSize = 4096 } = {}) {
  const want = tier === 'desktop' ? 2048 : tier === 'mobile' ? 1536 : 1024;
  return Math.max(256, Math.min(want, maxTextureSize));
}
