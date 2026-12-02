// Inspector surfaces. Each accepted box becomes a rounded solid; boxes of the
// hull are smoothly merged into one cast form, the deck is one continuous
// plate and the glazing one sheet. Surfaces are meshed from a signed distance
// field (surface nets), then bent onto the ring. Plating seams fall on cell
// boundaries, so a reader can still count cells. Ambient occlusion is baked
// into vertex colours from the same field. The whole-ring picker and the
// accessible drawing keep the original coarse mesh.
import * as T from '../vendor/three/three.module.js';
import { CELL_SIZE, RADIUS, stationPoint } from './geometry.js';
import { BERTHS, CENTER, MATERIALS, SLICES } from './station.js';

const TICK = 2 * Math.PI / (BERTHS * SLICES);
const SLICE = TICK * RADIUS; // metric length of one slice at the mid lane
const BIG = 1e3;

// Edge radius in metres, shared by every finish of one surface (solid hull,
// glazing, deck). The merge radius is 1.66 x the edge radius, which keeps
// coplanar neighbours flush, and stays under half a cell, so every cell
// centre keeps its published height.
const surfaces = {
  alloy:    { color: MATERIALS.alloy, metalness: .74, roughness: .3, edge: .24, grain: 'brushed' },
  graphite: { color: MATERIALS.graphite, metalness: .58, roughness: .44, edge: .24, grain: 'panel' },
  cobalt:   { color: MATERIALS.cobalt, metalness: .3, roughness: .38, edge: .24, coat: .5, grain: 'panel' },
  ice:      { color: '#5fcadb', metalness: 0, roughness: .06, edge: .34, glass: true },
  amber:    { color: MATERIALS.amber, metalness: .05, roughness: .3, edge: .24, coat: .8, glow: '#ff8d2a', grain: 'panel' },
  copper:   { color: MATERIALS.copper, metalness: .9, roughness: .3, edge: .24, grain: 'brushed' },
  jade:     { color: MATERIALS.jade, metalness: 0, roughness: .34, edge: .24, coat: 1, grain: 'panel' },
  iris:     { color: MATERIALS.iris, metalness: .32, roughness: .3, edge: .24, pearl: true, grain: 'panel' },
  collar:   { color: '#aebdc4', metalness: .78, roughness: .3, edge: .24, grain: 'brushed' },
  deck:     { color: '#4a6880', metalness: .2, roughness: .78, edge: .12, grain: 'plate', env: .4 },
  route:    { color: '#efb469', metalness: .18, roughness: .62, edge: .12, grain: 'plate', env: .6 },
};

// ---------- procedural surface textures (one cell per repeat) ----------

function random(seed) {
  return () => ((seed = Math.imul(seed ^ seed >>> 15, 2246822507) + 0x6d2b79f5 | 0) >>> 0) / 4294967296;
}

function texture(size, paint, { srgb = true } = {}) {
  const pixels = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
    const rgba = paint((x + .5) / size, (y + .5) / size, x, y);
    pixels.set(rgba.length === 4 ? rgba : [...rgba, 255], 4 * (y * size + x));
  }
  const map = new T.DataTexture(pixels, size, size);
  if (srgb) map.colorSpace = T.SRGBColorSpace;
  map.wrapS = map.wrapT = T.RepeatWrapping;
  map.generateMipmaps = true;
  map.minFilter = T.LinearMipmapLinearFilter;
  map.magFilter = T.LinearFilter;
  map.anisotropy = 4;
  map.needsUpdate = true;
  return map;
}

const clamp255 = v => Math.max(0, Math.min(255, Math.round(v)));

function grains() {
  const rand = random(27);
  const streak = Array.from({ length: 128 }, () => rand());
  const fleck = Array.from({ length: 128 * 128 }, () => rand());
  const seam = (u, v, width) => Math.min(u, 1 - u, v, 1 - v) < width;
  // A hairline joint, no bevel: the plating reads as one sheet.
  const joint = (u, v, depth) => Math.min(u, 1 - u, v, 1 - v) < .007 ? 1 - depth : 1;
  // Hull and glazing tiles span two cells; deck plates span one.
  const wide = map => { map.repeat.set(.5, .5); return map; };
  const panel = wide(texture(128, (u, v, x, y) => {
    const g = (236 + 8 * (fleck[y * 128 + x] - .5)) * joint(u, v, .2);
    return [g, g, g];
  }));
  const brushed = wide(texture(128, (u, v, x, y) => {
    const g = (234 + 18 * streak[y] + 3 * fleck[y * 128 + x]) * joint(u, v, .18);
    return [g, g, g];
  }));
  // Deck plate: a joint at every cell edge, a faint tread and corner fasteners.
  const plate = texture(128, (u, v, x, y) => {
    const tread = ((x + y) % 12 < 1.5 || (x - y + 256) % 12 < 1.5) ? 1.035 : .985;
    const bolt = [[.1, .1], [.9, .1], [.1, .9], [.9, .9]].some(([a, b]) => Math.hypot(u - a, v - b) < .028);
    const g = (bolt ? 214 : 236 * tread + 6 * (fleck[y * 128 + x] - .5)) * joint(u, v, .34);
    return [g, g, g];
  });
  // Roughness (green channel): brushed streaks run along the slice.
  const roughness = texture(128, (u, v, x, y) => {
    const g = seam(u, v, .008) ? 255 : 170 + 70 * streak[y] * (.75 + .25 * fleck[y * 128 + x]);
    return [g, g, g];
  }, { srgb: false });
  // Glazing: thin mullions every two cells; the pane itself transmits.
  const frame = (u, v) => Math.min(u, 1 - u, v, 1 - v) < .012;
  const glass = wide(texture(128, (u, v) => frame(u, v) ? [96, 110, 114] : [255, 255, 255]));
  const clear = wide(texture(128, (u, v) => {
    const g = frame(u, v) ? 255 : 196;
    return [g, g, g];
  }, { srgb: false }));
  return { panel, brushed, plate, roughness, glass, clear };
}

let shared;
export function hullFinishes() {
  shared ??= grains();
  const g = shared;
  return Object.fromEntries(Object.entries(surfaces).map(([name, f]) => {
    const common = { color: f.color, metalness: f.metalness, roughness: f.roughness, vertexColors: true };
    let material;
    if (f.glass) {
      // Translucent rather than transmissive: no second scene pass on phones.
      material = new T.MeshPhysicalMaterial({ ...common, map: g.glass, alphaMap: g.clear, transparent: true,
        opacity: 1, ior: 1.42, specularIntensity: 1, clearcoat: .7, clearcoatRoughness: .04, envMapIntensity: 1.6 });
    } else if (f.pearl) {
      material = new T.MeshPhysicalMaterial({ ...common, map: g[f.grain], roughnessMap: g.roughness,
        iridescence: .75, iridescenceIOR: 1.6 });
    } else {
      // Enamel and resin take a glossier base instead of a second clear-coat lobe.
      material = new T.MeshStandardMaterial({ ...common, map: g[f.grain], roughnessMap: g.roughness,
        ...(f.coat && { roughness: f.roughness * (1 - .45 * f.coat), envMapIntensity: 1 + .5 * f.coat }),
        ...(f.glow && { emissive: f.glow, emissiveIntensity: .32 }), ...(f.env && { envMapIntensity: f.env }) });
    }
    material.name = name;
    return [name, material];
  }));
}

// ---------- signed distance field of rounded boxes ----------

// Box in metric station coordinates: x along the slices, y up, z across lanes.
function box([s, r, y], [w, d, h], finish, order) {
  const lo = [s * SLICE, y * CELL_SIZE, r * CELL_SIZE];
  const hi = [(s + w) * SLICE, (y + h) * CELL_SIZE, (r + d) * CELL_SIZE];
  const half = lo.map((v, i) => (hi[i] - v) / 2);
  const rad = Math.min(surfaces[finish].edge, .45 * Math.min(...half) * 2);
  return { lo, hi, finish, order, rad, k: 1.66 * rad,
    c: lo.map((v, i) => v + half[i]), h: half.map(v => v - rad) };
}

function boxDistance(b, x, y, z) {
  const qx = Math.abs(x - b.c[0]) - b.h[0], qy = Math.abs(y - b.c[1]) - b.h[1], qz = Math.abs(z - b.c[2]) - b.h[2];
  const ox = qx > 0 ? qx : 0, oy = qy > 0 ? qy : 0, oz = qz > 0 ? qz : 0;
  return Math.sqrt(ox * ox + oy * oy + oz * oz) + Math.min(Math.max(qx, qy, qz), 0) - b.rad;
}

function smin(a, b, k) {
  const h = k - Math.abs(a - b);
  return h <= 0 ? Math.min(a, b) : Math.min(a, b) - h * h / (4 * k);
}

function field(boxes, smooth = true) {
  const reach = 1.2;
  function at(x, y, z) {
    let d = BIG;
    for (const b of boxes) {
      if (x < b.lo[0] - reach || x > b.hi[0] + reach || y < b.lo[1] - reach || y > b.hi[1] + reach ||
          z < b.lo[2] - reach || z > b.hi[2] + reach) continue;
      const v = boxDistance(b, x, y, z);
      d = smooth ? smin(d, v, b.k) : Math.min(d, v);
    }
    return d;
  }
  const e = 1e-3, out = [0, 0, 0];
  function normal(x, y, z) {
    // Tetrahedral gradient: four samples instead of six.
    const a = at(x + e, y - e, z - e), b = at(x - e, y - e, z + e), c = at(x - e, y + e, z - e), d = at(x + e, y + e, z + e);
    out[0] = a - b - c + d; out[1] = -a - b + c + d; out[2] = -a + b - c + d;
    const len = Math.hypot(...out) || 1;
    return [out[0] / len, out[1] / len, out[2] / len];
  }
  return { boxes, at, normal };
}

// Material of a surface point: the nearest box; on a tie the later one wins,
// as it does in the cell mesh.
function owner(boxes, x, y, z) {
  let best = Infinity, finish = null;
  for (const b of boxes) {
    const v = boxDistance(b, x, y, z);
    if (v <= best + 2e-3) { best = Math.min(best, v); finish = b.finish; }
  }
  return finish;
}

const CORNERS = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0], [0, 0, 1], [1, 0, 1], [0, 1, 1], [1, 1, 1]];
const EDGES = [[0, 1], [2, 3], [4, 5], [6, 7], [0, 2], [1, 3], [4, 6], [5, 7], [0, 4], [1, 5], [2, 6], [3, 7]];

// Naive surface nets: one vertex per sign-changing cube, one quad per
// sign-changing grid edge. Vertices are then projected onto the exact field.
function surfaceNets(f, step) {
  const pad = 2 * step + Math.max(...f.boxes.map(b => b.k));
  const lo = [0, 1, 2].map(a => Math.min(...f.boxes.map(b => b.lo[a])) - pad);
  const hi = [0, 1, 2].map(a => Math.max(...f.boxes.map(b => b.hi[a])) + pad);
  const [nx, ny, nz] = lo.map((v, a) => Math.ceil((hi[a] - v) / step) + 1);
  const index = (i, j, k) => i + nx * (j + ny * k);
  const values = new Float32Array(nx * ny * nz).fill(BIG);
  for (const b of f.boxes) {
    const range = a => [Math.max(0, Math.floor((b.lo[a] - pad - lo[a]) / step)), Math.min([nx, ny, nz][a] - 1, Math.ceil((b.hi[a] + pad - lo[a]) / step))];
    const [[i0, i1], [j0, j1], [k0, k1]] = [range(0), range(1), range(2)];
    for (let k = k0; k <= k1; k++) for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) {
      const n = index(i, j, k);
      values[n] = smin(values[n], boxDistance(b, lo[0] + i * step, lo[1] + j * step, lo[2] + k * step), b.k);
    }
  }
  const cubes = new Int32Array(nx * ny * nz).fill(-1);
  const points = [];
  const g = new Float64Array(8);
  const corner = CORNERS.map(([a, b, d]) => a + nx * (b + ny * d));
  for (let k = 0; k < nz - 1; k++) for (let j = 0; j < ny - 1; j++) {
    let n = index(0, j, k);
    for (let i = 0; i < nx - 1; i++, n++) {
      let mask = 0;
      for (let c = 0; c < 8; c++) {
        const v = values[n + corner[c]];
        g[c] = v;
        if (v < 0) mask |= 1 << c;
      }
      if (mask === 0 || mask === 255) continue;
      let sx = 0, sy = 0, sz = 0, count = 0;
      for (let e = 0; e < 12; e++) {
        const a = EDGES[e][0], b = EDGES[e][1];
        if ((g[a] < 0) === (g[b] < 0)) continue;
        const t = g[a] / (g[a] - g[b]);
        const p = CORNERS[a], q = CORNERS[b];
        sx += p[0] + t * (q[0] - p[0]); sy += p[1] + t * (q[1] - p[1]); sz += p[2] + t * (q[2] - p[2]);
        count++;
      }
      cubes[n] = points.length / 3;
      points.push(lo[0] + (i + sx / count) * step, lo[1] + (j + sy / count) * step, lo[2] + (k + sz / count) * step);
    }
  }
  const quads = [];
  // For an edge along each axis, the index offsets of the four cubes sharing it.
  const sx = 1, sy = nx, sz = nx * ny;
  const along = [[sx, [-sy - sz, -sz, 0, -sy]], [sy, [-sx - sz, -sz, 0, -sx]], [sz, [-sx - sy, -sy, 0, -sx]]];
  for (let k = 1; k < nz - 1; k++) for (let j = 1; j < ny - 1; j++) {
    let n = index(1, j, k);
    for (let i = 1; i < nx - 1; i++, n++) {
      const inside = values[n] < 0;
      for (let a = 0; a < 3; a++) {
        if ((values[n + along[a][0]] < 0) === inside) continue;
        const o = along[a][1];
        const q0 = cubes[n + o[0]], q1 = cubes[n + o[1]], q2 = cubes[n + o[2]], q3 = cubes[n + o[3]];
        if (q0 >= 0 && q1 >= 0 && q2 >= 0 && q3 >= 0) quads.push([q0, q1, q2, q3]);
      }
    }
  }
  // Project each vertex onto the exact surface along the field gradient.
  for (let v = 0; v < points.length; v += 3) {
    for (let pass = 0; pass < 3; pass++) {
      const d = f.at(points[v], points[v + 1], points[v + 2]);
      if (Math.abs(d) < 1e-5) break;
      const n = f.normal(points[v], points[v + 1], points[v + 2]);
      const move = Math.max(-step, Math.min(step, d));
      for (let c = 0; c < 3; c++) points[v + c] -= move * n[c];
    }
  }
  return { points, quads };
}

// Baked ambient occlusion: how much of the hull, deck and glazing lies within
// a short reach along the surface normal.
function occlusion(all, p, n) {
  let occ = 0, weight = 1;
  for (const d of [.1, .22, .38, .6, .9]) {
    const free = all.at(p[0] + n[0] * d, p[1] + n[1] * d, p[2] + n[2] * d);
    occ += weight * Math.max(0, d - free) / d;
    weight *= .6;
  }
  return Math.max(.3, 1 - .62 * occ);
}

function solidBoxes(data, cutaway) {
  const hull = [], deck = [], ice = [];
  let order = 0;
  const add = (list, at, size, finish) => {
    const height = cutaway ? Math.min(size[2], 2 - at[2]) : size[2];
    if (height > 0) list.push(box(at, [size[0], size[1], height], finish, order++));
  };
  // A deck plate spans adjacent slices with the same footprint.
  for (let s = 0; s < SLICES;) {
    const row = data.floor[s];
    let end = s + 1;
    while (end < SLICES && data.floor[end] === row) end++;
    for (const run of row.matchAll(/#+/g)) add(deck, [s, run.index, -1], [end - s, run[0].length, 1], cutaway ? 'route' : 'deck');
    s = end;
  }
  for (const s of [0, SLICES - 1]) {
    for (const r of [CENTER - 1, CENTER + 1]) add(hull, [s, r, -1], [1, 1, 3], 'collar');
    add(hull, [s, CENTER - 1, 2], [1, 3, 1], 'collar');
  }
  for (const shape of data.shapes) add(shape.material === 'ice' ? ice : hull, shape.at, shape.size, shape.material);
  return { hull, deck, ice };
}

// Mesh one field. Returns { finish: { positions, normals, uvs, shade, index } }
// in metric coordinates, split by owning material and by projection axis so
// each plating seam stays straight.
function meshField(f, step, all, single) {
  const { points, quads } = surfaceNets(f, step);
  const count = points.length / 3;
  const normals = new Float32Array(points.length), shade = new Float32Array(count);
  for (let v = 0; v < count; v++) {
    const p = [points[3 * v], points[3 * v + 1], points[3 * v + 2]];
    const n = f.normal(...p);
    normals.set(n, 3 * v);
    shade[v] = occlusion(all, p, n);
  }
  const parts = {};
  for (const quad of quads) {
    let cx = 0, cy = 0, cz = 0, nx = 0, ny = 0, nz = 0;
    for (const v of quad) {
      cx += points[3 * v] / 4; cy += points[3 * v + 1] / 4; cz += points[3 * v + 2] / 4;
      nx += normals[3 * v]; ny += normals[3 * v + 1]; nz += normals[3 * v + 2];
    }
    const finish = single ?? owner(f.boxes, cx, cy, cz);
    const axis = Math.abs(ny) >= Math.abs(nx) && Math.abs(ny) >= Math.abs(nz) ? 1 : Math.abs(nx) >= Math.abs(nz) ? 0 : 2;
    const part = parts[finish] ??= { map: new Map(), vertices: [], faces: [] };
    const ids = quad.map(v => {
      const key = v * 3 + axis;
      if (!part.map.has(key)) { part.map.set(key, part.vertices.length); part.vertices.push([v, axis]); }
      return part.map.get(key);
    });
    part.faces.push(ids[0], ids[1], ids[2], ids[0], ids[2], ids[3]);
  }
  return { points, normals, shade, parts };
}

// Bend a metric part onto the ring and build its buffers.
function bend(berth, mesh, part, colour = null) {
  const { points, normals, shade } = mesh;
  const n = part.vertices.length;
  const position = new Float32Array(3 * n), normal = new Float32Array(3 * n), uv = new Float32Array(2 * n), color = new Float32Array(3 * n);
  const tint = colour && new T.Color(colour);
  part.vertices.forEach(([v, axis], i) => {
    const x = points[3 * v], y = points[3 * v + 1], z = points[3 * v + 2];
    const s = x / SLICE, r = z / CELL_SIZE, level = y / CELL_SIZE;
    position.set(stationPoint(berth, s, r, level), 3 * i);
    const theta = ((berth - 1) * SLICES + s) * TICK;
    const lx = normals[3 * v], ly = normals[3 * v + 1], lz = normals[3 * v + 2];
    normal.set([-Math.sin(theta) * lx + Math.cos(theta) * lz, ly, Math.cos(theta) * lx + Math.sin(theta) * lz], 3 * i);
    uv.set(axis === 1 ? [s, r] : axis === 0 ? [r, level] : [s, level], 2 * i);
    const a = shade[v];
    color.set(tint ? [tint.r * a, tint.g * a, tint.b * a] : [a, a, a], 3 * i);
  });
  // Outward winding: compare each triangle with its vertex normals.
  const faces = part.faces.slice();
  const p = i => [position[3 * i], position[3 * i + 1], position[3 * i + 2]];
  for (let t = 0; t < faces.length; t += 3) {
    const [a, b, c] = [p(faces[t]), p(faces[t + 1]), p(faces[t + 2])];
    const u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], w = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
    const cross = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]];
    let dot = 0;
    for (const v of faces.slice(t, t + 3)) for (let c2 = 0; c2 < 3; c2++) dot += cross[c2] * normal[3 * v + c2];
    if (dot < 0) [faces[t + 1], faces[t + 2]] = [faces[t + 2], faces[t + 1]];
  }
  const geo = new T.BufferGeometry();
  geo.setAttribute('position', new T.BufferAttribute(position, 3));
  geo.setAttribute('normal', new T.BufferAttribute(normal, 3));
  geo.setAttribute('uv', new T.BufferAttribute(uv, 2));
  geo.setAttribute('color', new T.BufferAttribute(color, 3));
  geo.setIndex(n > 65535 ? new T.Uint32BufferAttribute(faces, 1) : new T.Uint16BufferAttribute(faces, 1));
  geo.computeBoundingSphere();
  return geo;
}

function meshes(data, { cutaway = false, step = .23 } = {}) {
  const boxes = solidBoxes(data, cutaway);
  const all = field([...boxes.hull, ...boxes.deck, ...boxes.ice], false);
  const out = [];
  for (const [list, single] of [[boxes.deck, cutaway ? 'route' : 'deck'], [boxes.hull, null], [boxes.ice, 'ice']]) {
    if (!list.length) continue;
    const mesh = meshField(field(list), step, all, single);
    for (const [finish, part] of Object.entries(mesh.parts)) out.push({ finish, mesh, part });
  }
  return out;
}

export function createHull(data, finishes, { cutaway = false } = {}) {
  const group = new T.Group(), berth = Number(data.id.slice(1));
  for (const { finish, mesh, part } of meshes(data, { cutaway })) {
    const solid = new T.Mesh(bend(berth, mesh, part), finishes[finish]);
    solid.name = finish;
    solid.castShadow = solid.receiveShadow = true;
    group.add(solid);
  }
  return group;
}

// The whole-ring view: one coarser vertex-coloured geometry per module.
const ringTints = { ...MATERIALS, collar: '#adc7d8', deck: '#4c7b92', route: '#efb469' };
export function ringHull(data) {
  const berth = Number(data.id.slice(1));
  const parts = meshes(data, { step: .62 }).map(({ finish, mesh, part }) => bend(berth, mesh, part, ringTints[finish]));
  const geo = new T.BufferGeometry();
  const total = parts.reduce((n, g) => n + g.getAttribute('position').count, 0);
  for (const [name, size] of [['position', 3], ['normal', 3], ['color', 3]]) {
    const array = new Float32Array(total * size);
    let offset = 0;
    for (const g of parts) { array.set(g.getAttribute(name).array, offset); offset += g.getAttribute(name).array.length; }
    geo.setAttribute(name, new T.BufferAttribute(array, size));
  }
  const faces = [];
  let base = 0;
  for (const g of parts) {
    for (const v of g.index.array) faces.push(v + base);
    base += g.getAttribute('position').count;
    g.dispose();
  }
  geo.setIndex(total > 65535 ? new T.Uint32BufferAttribute(faces, 1) : new T.Uint16BufferAttribute(faces, 1));
  geo.computeBoundingSphere();
  return geo;
}
