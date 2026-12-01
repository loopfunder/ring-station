import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { checkModule, catalogueSpec } from './module.mjs';
import { makeItems } from './make-items.mjs';

const root = new URL('../../', import.meta.url);
const authored = new Set(['m004', 'm014', 'm024']);
const read = (path) => JSON.parse(readFileSync(new URL(path, root), 'utf8'));
const finishes = ['cobalt', 'copper', 'jade', 'iris', 'amber'];

// Repeatable berth studies. Each draws a passage, one continuous girder,
// cross ribs and (where floor clearance permits) equipment feet below them.
function buildStudy(item, revision) {
  const berth = Number(item.item_id.slice(1));
  const tier = Math.floor((berth - 4) / 10);
  let state = berth * 1021 + revision * 191;
  function between(low, high) {
    state = (Math.imul(1664525, state) + 1013904223) >>> 0;
    return low + Math.floor((state / 2 ** 32) * (high - low + 1));
  }
  const bend = 3 + tier;
  const cut = between(4, 7);
  const floor = Array.from({ length: 12 }, (_, s) => {
    if (s === 0 || s === 11) return '...#...';
    // The gate at cut forces the shortest route out to bend. An unbroken
    // lane on each side returns it to the other end without a second detour.
    const inner = s === cut ? bend : between(0, 3);
    const outer = between(bend, 6);
    return Array.from({ length: 7 }, (_, r) => r >= inner && r <= outer ? '#' : '.').join('');
  });
  const shapes = [];
  function box(s, r, h, length, width, height, material) {
    shapes.push({ at: [s, r, h], size: [length, width, height], material });
  }
  const spine = between(2, 4);
  const finish = finishes[berth % finishes.length];
  box(1, spine, 2, 10, 1, 1, 'graphite');
  // Alternate complete crossbars and cantilevers. Distinct starting slices,
  // widths and centreline lengths leave repeated open sight lines.
  const stations = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10];
  for (let i = stations.length - 1; i > 0; i--) {
    const j = between(0, i);
    [stations[i], stations[j]] = [stations[j], stations[i]];
  }
  for (const s of stations.slice(0, 4 + tier * 2)) {
    const inner = between(0, spine - 1);
    const outer = between(spine, 6);
    box(s, inner, 3, 1, outer - inner + 1, 1, 'alloy');
  }
  // Side pods hang from crossbars or the axial girder. A foot may occupy
  // the low levels only where that lane is outside the walkable floor.
  for (const side of [-1, 1]) {
    const lane = spine + side;
    const start = between(1, 4);
    const length = between(4, 11 - start);
    box(start, lane, 2, length, 1, 1, finish);
  }
  if (tier > 0) {
    const footLane = between(0, bend - 1);
    // A service face at the gate runs back to the girder at roof height.
    const low = Math.min(footLane, spine);
    const high = Math.max(footLane, spine);
    for (let lane = low; lane <= high; lane++) {
      if (!shapes.some(({ at, size }) => at[0] <= cut && cut < at[0] + size[0] &&
          at[1] === lane && at[2] === 2)) box(cut, lane, 2, 1, 1, 1, finish);
    }
    box(cut, footLane, 0, 1, 1, 2, 'amber');
  }
  return { id: item.item_id, title: item.title, floor, shapes };
}

// First passing revisions from the fixed 30-berth calibration.
const revisions = { m021: 1, m026: 4, m027: 10, m028: 6, m029: 2, m030: 6, m032: 1 };
export function makeWitness(item) {
  if (authored.has(item.item_id)) return read('test/fixtures/modules/' + item.item_id + '.json');
  return buildStudy(item, revisions[item.item_id] ?? 0);
}

function main() {
  const existing = [];
  // Reproduce the fixed commissioning study even after the desk fills berths.
  for (const id of ['m001', 'm002', 'm003', 'm060']) {
    const text = readFileSync(new URL('modules/' + id + '.json', root), 'utf8');
    const spec = catalogueSpec(text, id);
    const result = checkModule(text, { expectedId: id, spec });
    if (!result.ok) throw new Error(id + ': ' + result.reason);
    existing.push({ id, fingerprint: result.fingerprint, minDistance: spec.minDistance });
  }
  const proofs = makeItems().map((item) => {
    const data = makeWitness(item);
    const text = JSON.stringify(data, null, 2) + '\n';
    const result = checkModule(text, { expectedId: data.id, spec: item.spec, existing });
    if (!result.ok) throw new Error(data.id + ': ' + result.reason);
    existing.push({ id: data.id, fingerprint: result.fingerprint, minDistance: item.spec.minDistance });
    return { id: data.id, text };
  });
  const dir = new URL('witnesses/', root);
  mkdirSync(dir, { recursive: true });
  for (const { id, text } of proofs) writeFileSync(new URL(id + '.json', dir), text);
  console.log(proofs.length + ' distinct passing witnesses');
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main();
