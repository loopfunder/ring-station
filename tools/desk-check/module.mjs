#!/usr/bin/env node
// Trusted base-branch checker. The contribution is read only as bounded JSON.
import { createHash } from 'node:crypto';
import { lstatSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import {
  BERTHS, SLICES, LANES, HEIGHT, CENTER, MAX_SHAPES, MAX_BYTES, MATERIALS,
  moduleId, isModuleId, deckIndex, solidIndex, flangeCells,
} from '../../src/station.js';
import { decodeUtf8, finish, readBytes, safeText, summary } from './lib/common.mjs';
import { parseStrictJson } from './lib/strict-json.mjs';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const TOP_FIELDS = ['id', 'title', 'floor', 'shapes'];
const SHAPE_FIELDS = ['at', 'size', 'material'];
const DECK_CELLS = SLICES * LANES;
const SOLID_CELLS = DECK_CELLS * HEIGHT;
const FLANGE_FLOOR = '...#...';
const PLANAR_STEPS = [[-1, 0], [1, 0], [0, -1], [0, 1]];
const SOLID_STEPS = [[-1, 0, 0], [1, 0, 0], [0, -1, 0], [0, 1, 0], [0, 0, -1], [0, 0, 1]];
const FLANGE_SUPPORT = new Set(flangeCells(0).filter(([, , y]) => y >= 0).map(([, r, y]) => r * HEIGHT + y));
const REFS = { maxShapes: [1, MAX_SHAPES], minSolidCells: [1, (SLICES - 2) * LANES * HEIGHT], minRouteCells: [SLICES, (SLICES - 2) * LANES + 2] };

const reject = (reason) => ({ ok: false, reason });
const within = (n, size) => n >= 0 && n < size;
const record = (value) => value !== null && typeof value === 'object' && !Array.isArray(value);
const plainIntTriple = (value) => Array.isArray(value) && value.length === 3 && value.every(Number.isSafeInteger);

function fieldError(value, fields, label) {
  if (!record(value)) return `${label} must be an object`;
  const unknown = Object.keys(value).find((key) => !fields.includes(key));
  if (unknown !== undefined) return `${label} has an unknown field; use only ${fields.join(', ')}`;
  const missing = fields.find((key) => !Object.hasOwn(value, key));
  if (missing) return `${label} is missing ${missing}`;
  return null;
}

const CRAFT = { minSideCells: [1, 60], minSections: [1, 10], minLanes: [1, 7], minLevels: [1, 4], minDistance: [1, 100] };

function validSpec(spec, historical = false) {
  const limits = historical ? REFS : { ...REFS, ...CRAFT };
  return record(spec) && Object.keys(spec).length === Object.keys(limits).length &&
    Object.entries(limits).every(([key, [min, max]]) =>
      Object.hasOwn(spec, key) && Number.isSafeInteger(spec[key]) && spec[key] >= min && spec[key] <= max);
}

// The loops below are bounded by 84 floor cells, 336 solid cells, six
// neighbors per cell, 24 prisms and four possible reflections. The parser
// and field walks are bounded by 32 KiB and four nested containers.
function floorMap(rows) {
  if (!Array.isArray(rows) || rows.length !== SLICES) return reject('floor must have 12 rows');
  const deck = new Uint8Array(DECK_CELLS);
  let count = 0;
  for (const [s, row] of rows.entries()) {
    if (typeof row !== 'string' || row.length !== LANES || /[^#.]/.test(row)) {
      return reject(`floor row ${s} must have 7 characters using only # and .`);
    }
    if ((s === 0 || s === SLICES - 1) && row !== FLANGE_FLOOR) {
      return reject(`floor row ${s} must be ${FLANGE_FLOOR} at the flange`);
    }
    for (let r = 0; r < LANES; r++) {
      if (row[r] !== '#') continue;
      deck[deckIndex(s, r)] = 1;
      count++;
    }
  }
  return { ok: true, deck, count };
}

function solidMap(shapes, deck, spec) {
  if (!Array.isArray(shapes) || shapes.length < 1 || shapes.length > spec.maxShapes) {
    return reject(`shapes must contain 1 through ${spec.maxShapes} shapes for this berth`);
  }
  const solid = new Uint8Array(SOLID_CELLS);
  let count = 0;
  for (const [i, shape] of shapes.entries()) {
    const label = `shape ${i + 1}`;
    const fields = fieldError(shape, SHAPE_FIELDS, label);
    if (fields) return reject(fields);
    const { at, size, material } = shape;
    if (!plainIntTriple(at) || !plainIntTriple(size)) return reject(`${label}: at and size must each be 3 safe integers`);
    if (size.some((n) => n < 1)) return reject(`${label}: all size values must be positive`);
    if (typeof material !== 'string' || !Object.hasOwn(MATERIALS, material)) {
      return reject(`${label}: material must be one of ${Object.keys(MATERIALS).join(', ')}`);
    }
    // Test before addition so even extreme safe integers can't change the bounds.
    const limits = [SLICES, LANES, HEIGHT];
    if (at.some((n, axis) => !within(n, limits[axis]) || size[axis] > limits[axis] - n)) {
      return reject(`${label} leaves the 12 by 7 by 4 envelope; adjust at or size`);
    }
    const [start, inner, bottom] = at;
    const [end, outer, top] = at.map((n, axis) => n + size[axis]);
    if (start === 0 || end === SLICES) return reject(`${label} enters a flange slice; use only slices 1 through 10`);
    for (let s = start; s < end; s++) {
      for (let r = inner; r < outer; r++) {
        for (let y = bottom; y < top; y++) {
          const cell = solidIndex(s, r, y);
          if (solid[cell]) return reject(`${label} overlaps another shape at [${s}, ${r}, ${y}]`);
          if (y < 2 && deck[deckIndex(s, r)]) {
            return reject(`${label} blocks headroom at floor cell [${s}, ${r}]; keep heights 0 and 1 clear above every #`);
          }
          solid[cell] = 1;
          count++;
        }
      }
    }
  }
  if (count < spec.minSolidCells) return reject(`use at least ${spec.minSolidCells} solid cells; the shapes fill ${count}`);
  return { ok: true, solid, count };
}

function corridor(deck, count) {
  const distance = new Uint8Array(DECK_CELLS);
  const start = deckIndex(0, CENTER);
  const finish = deckIndex(SLICES - 1, CENTER);
  const queue = [start];
  distance[start] = 1;
  for (let i = 0; i < queue.length && i < DECK_CELLS; i++) {
    const cell = queue[i];
    const s = Math.floor(cell / LANES);
    const r = cell % LANES;
    for (const [ds, dr] of PLANAR_STEPS) {
      const a = s + ds;
      const b = r + dr;
      if (!within(a, SLICES) || !within(b, LANES)) continue;
      const next = deckIndex(a, b);
      if (!deck[next] || distance[next]) continue;
      distance[next] = distance[cell] + 1;
      queue.push(next);
    }
  }
  if (!distance[finish]) return reject('connect flange A to flange B with floor cells sharing edges');
  if (queue.length !== count) return reject('connect all floor cells to the flange route or remove isolated floor cells');
  return { ok: true, length: distance[finish] };
}

function unsupportedCell(solid, count) {
  const seen = new Uint8Array(SOLID_CELLS);
  const queue = [];
  // The floor and its clear headroom cannot support a solid directly.
  // Anchor arbitrary connected solid groups through a fixed flange face.
  for (let s = 1; s < SLICES - 1; s++) {
    for (let r = 0; r < LANES; r++) {
      for (let y = 0; y < HEIGHT; y++) {
        const cell = solidIndex(s, r, y);
        if (!solid[cell]) continue;
        const flangeAnchor = (s === 1 || s === SLICES - 2) && FLANGE_SUPPORT.has(r * HEIGHT + y);
        if (!flangeAnchor) continue;
        seen[cell] = 1;
        queue.push([s, r, y]);
      }
    }
  }
  for (let i = 0; i < queue.length && i < SOLID_CELLS; i++) {
    const [s, r, y] = queue[i];
    for (const [ds, dr, dy] of SOLID_STEPS) {
      const a = s + ds;
      const b = r + dr;
      const c = y + dy;
      if (!within(a, SLICES) || !within(b, LANES) || !within(c, HEIGHT)) continue;
      const next = solidIndex(a, b, c);
      if (!solid[next] || seen[next]) continue;
      seen[next] = 1;
      queue.push([a, b, c]);
    }
  }
  if (queue.length === count) return null;
  const cell = solid.findIndex((occupied, i) => occupied && !seen[i]);
  return [Math.floor(cell / (LANES * HEIGHT)), Math.floor(cell / HEIGHT) % LANES, cell % HEIGHT];
}

function orientations(deck, solid) {
  const alternatives = [];
  for (const reverse of [false, true]) {
    for (const mirror of [false, true]) {
      let bits = '';
      for (let s = 0; s < SLICES; s++) {
        for (let r = 0; r < LANES; r++) {
          const a = reverse ? SLICES - 1 - s : s;
          const b = mirror ? LANES - 1 - r : r;
          bits += deck[deckIndex(a, b)];
          for (let y = 0; y < HEIGHT; y++) bits += solid[solidIndex(a, b, y)];
        }
      }
      alternatives.push(bits);
    }
  }
  // The 420-bit canonical string is compared directly, without hash collisions.
  return alternatives.sort();
}

// Compare all reflected candidate grids to each peer's canonical grid. The
// denominator excludes shared empty space, so sparse roofs cannot appear close
// merely because both leave most of the berth empty.
function compareLayouts(views, existing, minimum) {
  for (const peer of existing) {
    if (views[0] === peer.fingerprint) return reject(`geometry is a copy of ${safeText(peer.id, 8)}; create a different deck or solid layout`);
    const required = Math.max(minimum, peer.minDistance ?? 0);
    if (!required) continue;
    let closest = 100;
    for (const view of views) {
      let changed = 0, occupied = 0;
      for (let i = 0; i < view.length; i++) {
        if (view[i] !== peer.fingerprint[i]) changed++;
        if (view[i] === '1' || peer.fingerprint[i] === '1') occupied++;
      }
      closest = Math.min(closest, 100 * changed / occupied);
    }
    if (closest < required) return reject(`near ${peer.id}: layout distance ${closest.toFixed(2)}%, this berth pair needs at least ${required}%. Move the deck or reshape the hull`);
  }
  return null;
}

function hullMeasures(solid, sideCells) {
  const lanes = new Set(), levels = new Set(), sections = new Set();
  for (let s = 1; s < SLICES - 1; s++) {
    let section = 0;
    for (let r = 0; r < LANES; r++) {
      for (let h = 0; h < HEIGHT; h++) {
        if (!solid[solidIndex(s, r, h)]) continue;
        section |= 1 << (r * HEIGHT + h);
        lanes.add(r);
        levels.add(h);
      }
    }
    if (section) sections.add(section);
  }
  return { minSideCells: sideCells, minSections: sections.size, minLanes: lanes.size, minLevels: levels.size };
}
const labels = { minSideCells: 'side deck cells', minSections: 'distinct hull sections', minLanes: 'occupied hull lanes', minLevels: 'occupied hull levels' };

export function checkModule(text, { expectedId, spec, existing = [] } = {}) {
  if (typeof text !== 'string') return reject('file must be UTF-8 JSON text');
  if (text.length > MAX_BYTES || Buffer.byteLength(text, 'utf8') > MAX_BYTES) {
    return reject(`file is too large to verify; maximum ${MAX_BYTES} bytes`);
  }
  if (!validSpec(spec) && !validSpec(spec, true)) return reject('no valid base spec for this berth; choose an available work item');
  let data;
  try {
    data = parseStrictJson(text, { maxDepth: 4, maxLength: MAX_BYTES, integersOnly: true });
  } catch (error) {
    if (error.message.startsWith('nesting deeper')) return reject('JSON is too large to verify; nesting may not exceed four containers');
    return reject(`invalid module JSON: ${safeText(error.message, 110)}`);
  }

  const fields = fieldError(data, TOP_FIELDS, 'module');
  if (fields) return reject(fields);
  if (!isModuleId(data.id)) return reject('id must be m001 through m060');
  if (data.id !== expectedId) return reject(`id must equal the file name (${safeText(expectedId, 8)})`);
  if (typeof data.title !== 'string' || data.title.length < 1 || data.title.length > 60 ||
      /[^A-Za-z0-9 '-]/.test(data.title) || !/^[A-Za-z0-9](?:[A-Za-z0-9 '-]*[A-Za-z0-9])?$/.test(data.title)) {
    return reject('title must be 1 to 60 plain characters, start and end with a letter or digit, and use only ASCII letters, digits, spaces, apostrophes or hyphens');
  }

  const floor = floorMap(data.floor);
  if (!floor.ok) return floor;
  const shapes = solidMap(data.shapes, floor.deck, spec);
  if (!shapes.ok) return shapes;
  const route = corridor(floor.deck, floor.count);
  if (!route.ok) return route;
  if (route.length < spec.minRouteCells) {
    return reject(`shortest flange route has ${route.length} cells; this berth needs at least ${spec.minRouteCells}. Remove shortcuts and add a bend`);
  }

  const unsupported = unsupportedCell(shapes.solid, shapes.count);
  if (unsupported) return reject(`solid at [${unsupported.join(', ')}] is unsupported; attach shapes by faces to a flange or another attached shape`);

  if (!Array.isArray(existing) || existing.length > BERTHS) return reject('base comparison is too large to verify');
  const views = orientations(floor.deck, shapes.solid);
  const collision = compareLayouts(views, existing, spec.minDistance ?? 0);
  if (collision) return collision;
  const measures = hullMeasures(shapes.solid, floor.count - route.length);
  for (const [key, amount] of Object.entries(measures)) {
    const label = amount === 1 ? labels[key].slice(0, -1) : labels[key];
    if (amount < spec[key]) return reject(`${amount} ${label}, this berth needs at least ${spec[key]} (add ${spec[key] - amount})`);
  }
  return {
    ok: true,
    fingerprint: views[0],
    orientations: views,
    measures,
    stats: { shapes: data.shapes.length, solidCells: shapes.count, floorCells: floor.count, routeCells: route.length },
  };
}

export function readModuleText(file, max = MAX_BYTES) {
  const decoded = decodeUtf8(readBytes(file, max));
  if (decoded.reason) throw new Error(decoded.reason);
  if (!decoded.text.length) throw new Error('file is empty');
  return decoded.text;
}

export function loadSpec(id, root = ROOT) {
  if (!isModuleId(id)) throw new Error('invalid berth id; use m001 through m060');
  const seed = isReserved(id);
  const file = seed ? 'seed-spec.json' : `items/${id}.json`;
  let item;
  try {
    item = parseStrictJson(readModuleText(join(root, 'desk', file), 8192));
  } catch (error) {
    if (error.code === 'ENOENT') throw new Error(`no base work item for ${id}; choose an available berth`);
    throw error;
  }
  if (!seed && (item?.item_id !== id || item?.slot_path !== `modules/${id}.json`)) {
    throw new Error(`base work item has a mismatched id or slot path for ${id}`);
  }
  const spec = seed ? item?.[id] : item?.spec;
  if (!validSpec(spec)) throw new Error(`invalid base spec for ${id}`);
  return spec;
}

const isReserved = id => Number(id.slice(1)) <= 3 || id === 'm060';

// The registry and base-reference reader alone may recheck exact historical
// bytes under their original limits. A fresh addition always uses loadSpec.
export function catalogueSpec(text, id, root = ROOT) {
  const current = loadSpec(id, root);
  const archive = parseStrictJson(readModuleText(join(root, 'desk', 'legacy.json'), MAX_BYTES));
  const record = archive[id];
  if (!record || createHash('sha256').update(text).digest('hex') !== record.sha256) return current;
  if (!validSpec(record.spec, true)) throw new Error(`invalid historical spec for ${id}`);
  return record.spec;
}

function loadExisting(dir, { root, skipId }) {
  // Probe only the 60 known names. Invalid base entries fail closed, so a
  // damaged registry cannot silently remove an entry from copy checking.
  if (!lstatSync(dir).isDirectory()) throw new Error('the existing module path must be a directory');
  const existing = [];
  for (let n = 1; n <= BERTHS; n++) {
    const id = moduleId(n);
    if (id === skipId) continue;
    let text;
    try {
      text = readModuleText(join(dir, `${id}.json`));
    } catch (error) {
      if (error.code === 'ENOENT') continue;
      throw new Error(`base module ${id} could not be read (${error.message})`);
    }
    const spec = catalogueSpec(text, id, root);
    const result = checkModule(text, { expectedId: id, spec });
    if (!result.ok) throw new Error(`base module ${id} is invalid (${result.reason})`);
    existing.push({ id, fingerprint: result.fingerprint, minDistance: spec.minDistance ?? 0 });
  }
  return existing;
}

export function evaluateModule(text, { id, root = ROOT, dir = join(root, 'modules'), local = false, catalogue = false }) {
  try {
    const spec = catalogue ? catalogueSpec(text, id, root) : loadSpec(id, root);
    if (!local && isReserved(id)) return reject('creator seed berths are reserved; choose an open work item');
    const result = checkModule(text, { expectedId: id, spec });
    if (!result.ok) return result;
    const existing = loadExisting(dir, { root, skipId: local ? id : undefined });
    return compareLayouts(result.orientations, existing, spec.minDistance ?? 0) ?? result;
  } catch (error) {
    return reject(error.message);
  }
}

export function moduleVerdict(id, result) {
  const { ok, stats, reason } = result;
  return {
    stage: 'module', accepted: ok, item_id: id, reason, stats,
    summary: ok ? `${id} (${stats.shapes} ${stats.shapes === 1 ? 'shape' : 'shapes'}, ${stats.solidCells} solid cells, ${stats.floorCells} floor cells, ${stats.routeCells}-cell route)` : undefined,
  };
}

function main() {
  const { values, positionals } = parseArgs({
    allowPositionals: true,
    options: { gate: { type: 'string' }, existing: { type: 'string' }, out: { type: 'string' }, id: { type: 'string' } },
  });
  const out = values.out ? resolve(values.out) : null;
  const end = (id, result) => {
    const verdict = moduleVerdict(id, result);
    summary(`### Module check\n\n${safeText(verdict.summary ?? verdict.reason)}`);
    process.exitCode = finish(out, verdict);
  };
  if (!values.gate && positionals.length !== 1) {
    console.log('usage: node tools/desk-check/module.mjs <module.json> [--id m004] [--existing modules]');
    process.exitCode = 2;
    return;
  }

  let id;
  try {
    if (values.gate) {
      const gate = parseStrictJson(readModuleText(values.gate, 8192));
      id = gate?.item_id;
      if (gate?.kind !== 'add' && gate?.kind !== 'remove') return end(id, reject('gate.json has an unknown kind'));
      if (!isModuleId(id) || gate.path !== `modules/${id}.json`) return end(id, reject('gate.json is missing a matching berth id and path'));
      if (gate.kind === 'remove') {
        const what = `removal of modules/${id}.json by the desk`;
        summary(`### Module check\n\n${what}`);
        process.exitCode = finish(out, { stage: 'module', kind: 'remove', accepted: true, item_id: id, summary: what });
        return;
      }
      if (!values.existing || gate.file !== 'submission.json') return end(id, reject('the check needs the base module folder and the extracted submission.json'));
      const bytes = readBytes(join(dirname(values.gate), 'submission.json'), MAX_BYTES);
      if (gate.bytes !== bytes.length || gate.sha256 !== createHash('sha256').update(bytes).digest('hex')) {
        return end(id, reject('the extracted file does not match gate.json'));
      }
      const decoded = decodeUtf8(bytes);
      const result = decoded.reason ? reject(decoded.reason) :
        evaluateModule(decoded.text, { id, dir: resolve(values.existing) });
      return end(id, result);
    }

    const file = positionals[0];
    id = values.id ?? basename(file, '.json');
    return end(id, evaluateModule(readModuleText(file), { id, dir: values.existing, local: true }));
  } catch (error) {
    return end(id, reject(error.message));
  }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main();
