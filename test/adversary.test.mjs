// Independent model of the published geometry rules. Only the adapter below
// calls production code. Coordinates here are half-open rectangular intervals.
import assert from 'node:assert/strict';
import test from 'node:test';
import { cpSync, chmodSync, mkdirSync, readFileSync, mkdtempSync, writeFileSync, rmSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
import { checkModule, readModuleText, evaluateModule } from '../tools/desk-check/module.mjs';
import { createHash } from 'node:crypto';
import { makeItems } from '../tools/desk-check/make-items.mjs';
import { makeWitness } from '../tools/desk-check/make-witnesses.mjs';
import { evaluateGate } from '../tools/desk-check/gate.mjs';

const root = fileURLToPath(new URL('../', import.meta.url));
const palette = ['alloy', 'graphite', 'cobalt', 'ice', 'amber', 'copper', 'jade', 'iris'];
const tiers = [
  { maxShapes: 8, minSolidCells: 12, minRouteCells: 12 },
  { maxShapes: 12, minSolidCells: 18, minRouteCells: 14 },
  { maxShapes: 24, minSolidCells: 24, minRouteCells: 16 },
];
const end = '...#...';
const box = (at, size, material = 'ice') => ({ at, size, material });
const fields = (o, keys) => o && typeof o === 'object' && !Array.isArray(o) &&
  Object.keys(o).length === keys.length && keys.every(k => Object.hasOwn(o, k));

function intervals(shape) {
  return shape.at.map((lo, i) => [lo, lo + shape.size[i]]);
}

function intersection(a, b) {
  return a.map(([lo, hi], i) => Math.min(hi, b[i][1]) - Math.max(lo, b[i][0]));
}

function touches(a, b) {
  const lengths = intersection(a, b);
  return lengths.every(n => n >= 0) && lengths.filter(n => n === 0).length === 1;
}

function judge(data, id, spec) {
  if (!fields(data, ['id', 'title', 'floor', 'shapes']) || data.id !== id ||
      !/^m\d{3}$/.test(id) || Number(id.slice(1)) < 1 || Number(id.slice(1)) > 60) return null;
  const { title, floor, shapes } = data;
  const alnum = c => typeof c === 'string' && /^[a-z0-9]$/i.test(c);
  if (typeof title !== 'string' || title.length > 60 || !alnum(title[0]) || !alnum(title.at(-1)) ||
      ![...title].every(c => alnum(c) || " '-".includes(c))) return null;
  if (!Array.isArray(floor) || floor.length !== 12 || floor[0] !== end || floor[11] !== end ||
      !floor.every(row => typeof row === 'string' && row.length === 7 && [...row].every(c => c === '#' || c === '.'))) return null;
  if (!Array.isArray(shapes) || shapes.length < 1 || shapes.length > spec.maxShapes) return null;
  const hull = [];
  let solidCells = 0;
  for (const shape of shapes) {
    if (!fields(shape, ['at', 'size', 'material']) || !palette.includes(shape.material) ||
        ![shape.size, shape.at].every(v => Array.isArray(v) && v.length === 3 && v.every(Number.isSafeInteger)) ||
        !shape.size.every(n => n > 0)) return null;
    const rect = intervals(shape);
    if (rect.some(([lo, hi], i) => lo < [1, 0, 0][i] || hi > [11, 7, 4][i])) return null;
    if (hull.some(other => intersection(rect, other).every(n => n > 0))) return null;
    hull.push(rect);
    solidCells += shape.size.reduce((a, b) => a * b, 1);
  }
  if (solidCells < spec.minSolidCells) return null;

  // Attach boxes as whole objects, including the two fixed frames as roots.
  const attached = [0, 11].flatMap(s => [
    [[s,s+1],[2,3],[-1,3]], [[s,s+1],[4,5],[-1,3]], [[s,s+1],[3,4],[2,3]],
  ]);
  const loose = new Set(hull);
  for (const rect of attached) {
    for (const part of loose) {
      if (touches(rect, part)) {
        attached.push(part);
        loose.delete(part);
      }
    }
  }
  if (loose.size) return null;
  const deck = [];
  for (let s = 0; s < 12; s++) {
    for (let r = 0; r < 7; r++) {
      if (floor[s][r] !== '#') continue;
      const clearance = [[s,s+1],[r,r+1],[0,2]];
      if (hull.some(part => intersection(clearance, part).every(n => n > 0))) return null;
      deck.push({ s, r, distance: s === 0 ? 1 : Infinity });
    }
  }
  // Relax all floor edges until no distance improves (at most |deck| passes).
  const neighbors = deck.map(a => deck.filter(b => Math.abs(a.s-b.s) + Math.abs(a.r-b.r) === 1));
  for (let pass = 0; pass < deck.length; pass++) {
    let changed = false;
    for (const [i, cell] of deck.entries()) {
      const next = Math.min(cell.distance, ...neighbors[i].map(n => n.distance + 1));
      if (next < cell.distance) { cell.distance = next; changed = true; }
    }
    if (!changed) break;
  }
  const routeCells = deck.at(-1).distance;
  if (deck.some(c => !Number.isFinite(c.distance)) || routeCells < spec.minRouteCells) return null;
  return { floorCells: deck.length, solidCells, routeCells, shapes: shapes.length };
}

function compare(data, spec, label) {
  const expected = judge(data, data.id, spec);
  const actual = checkModule(JSON.stringify(data), { expectedId: data.id, spec });
  assert.equal(actual.ok, Boolean(expected), label + ': ' + (actual.reason ?? 'accepted'));
  if (expected) assert.deepEqual(actual.stats, expected, label);
  return expected;
}

function deckRows(lane, first, last) {
  return Array.from({ length: 12 }, (_, s) => {
    if (s < first || s > last) return end;
    const row = Array(7).fill('.');
    row[lane] = '#';
    if (s === first || s === last) row.fill('#', Math.min(3, lane), Math.max(3, lane) + 1);
    return row.join('');
  });
}

const moduleAt = (floor = Array(12).fill(end), shapes = [box([1, 2, 2], [6, 2, 1])]) =>
  ({ id: 'm004', title: "O'Brien-7", floor, shapes });

test('independent box and distance model agrees on 1200 generated decks and hulls', t => {
  let state = 1234567;
  const draw = n => { state = (Math.imul(state, 1664525) + 1013904223) >>> 0; return Math.floor(state / 2 ** 32 * n); };
  let passes = 0;
  const distinct = new Set();
  for (let i = 0; i < 1200; i++) {
    const spec = tiers[i % 3];
    const floor = deckRows(draw(7), 1 + draw(4), 7 + draw(4));
    for (let j = 0; j < draw(7); j++) {
      const s = 1 + draw(10);
      const row = floor[s].split('');
      row[draw(7)] = '#';
      floor[s] = row.join('');
    }
    const width = 1 + draw(5), length = 1 + draw(10);
    const shapes = [box([draw(2) ? 1 : 11-length, draw(8-width), 2], [length,width,1 + draw(2)], palette[draw(8)])];
    if (i % 4 === 0) shapes.push(box([1+draw(10), draw(7), draw(4)], [1,1,1]));
    const data = moduleAt(floor, shapes);
    distinct.add(JSON.stringify([floor, shapes.map(({ at, size }) => [at, size])]));
    if (compare(data, spec, 'generated case ' + i)) passes++;
  }
  assert.ok(distinct.size >= 1150);
  assert.ok(passes >= 100 && 1200-passes >= 100);
  t.diagnostic(passes + ' accepted, ' + (1200-passes) + ' rejected, ' + distinct.size + ' distinct layouts');
});

test('each tier at its exact volume, shortest route and shape cap', () => {
  for (const [tier, spec] of tiers.entries()) {
    const floor = deckRows(3+tier, 1, 9);
    const pieces = [];
    // Lay a single connected layer, starting directly above the entrance.
    for (let i = 0; i < spec.minSolidCells; i++) {
      pieces.push(box([1 + i%6, 2 + Math.floor(i/6), 2], [1,1,1]));
    }
    while (pieces.length > spec.maxShapes) {
      const i = pieces.findIndex((a, i) => {
        const b = pieces[i+1];
        return b && b.at[1] === a.at[1] && a.at[0] + a.size[0] === b.at[0];
      });
      pieces[i].size[0] += pieces[i+1].size[0];
      pieces.splice(i+1, 1);
    }
    const m = moduleAt(floor, pieces);
    assert.deepEqual(compare(m, spec, 'tier ' + tier), {
      floorCells: spec.minRouteCells, routeCells: spec.minRouteCells, shapes: spec.maxShapes, solidCells: spec.minSolidCells,
    });
    const less = structuredClone(m);
    less.shapes.pop();
    assert.equal(compare(less, spec, 'one cell below volume'), null);
    const more = structuredClone(m);
    more.shapes.push(box([7,2,2],[1,1,1]));
    assert.equal(compare(more, spec, 'one shape above cap'), null);
    if (tier) assert.equal(compare({ ...m, floor: deckRows(2+tier,1,9) }, spec, 'next shorter route'), null);
  }
});

test('text limits, vocabulary, and exact byte boundaries', () => {
  const check = text => checkModule(text, { expectedId: 'm004', spec: tiers[0] }).ok;
  const m = moduleAt();
  const text = JSON.stringify(m);
  for (const title of ['0', 'a'.repeat(60), "0 -' X"]) assert.ok(check(JSON.stringify({ ...m, title })));
  for (const title of ['', 'a'.repeat(61), ' X', 'X-', 'é', 'A\n', 'A_B']) assert.ok(!check(JSON.stringify({ ...m, title })));
  for (const size of [32767,32768,32769]) assert.equal(check(text.padEnd(size)), size <= 32768);
  for (const material of palette) assert.ok(check(JSON.stringify(moduleAt(m.floor, [box([1,2,2],[6,2,1],material)]))));
  for (const value of ['2.0','2e0','02','9007199254740992','null','"2"']) {
    assert.ok(!check(text.replace('[1,2,2]', '[1,' + value + ',2]')));
  }
  for (const key of ['constructor','prototype','__proto__','additional','\\u0069d']) {
    assert.ok(!check(text.replace('{', '{"' + key + '":1,')));
  }
  for (const bad of [text.slice(0,-1),text+'{}','\ufeff'+text, text+'\x00', '', '[[]]']) assert.ok(!check(bad));
  for (const key of Object.keys(m)) {
    const copy = structuredClone(m);
    delete copy[key];
    assert.ok(!check(JSON.stringify(copy)));
  }
  for (const key of ['at','size','material']) {
    const copy = structuredClone(m);
    delete copy.shapes[0][key];
    assert.ok(!check(JSON.stringify(copy)));
  }
});

test('boundary files reject cleanly on the real bounded byte reader and parser', t => {
  const dir = mkdtempSync(join(root, '.boundary-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const file = join(dir, 'm004.json');
  const text = JSON.stringify(moduleAt());
  for (const [bytes, reason] of [
    [Buffer.alloc(0), /empty/], [Buffer.from([0xc3]), /UTF-8/], [Buffer.from([0xef,0xbb,0xbf]), /byte order/],
    [Buffer.from([0]), /NUL/], [Buffer.alloc(1024*1024,32), /too large/],
  ]) {
    writeFileSync(file, bytes);
    assert.throws(() => readModuleText(file), reason);
  }
  for (const [input, expected] of [[text.padEnd(32768),true], ['['.repeat(16000)+']'.repeat(16000),false]]) {
    writeFileSync(file, input);
    const run = spawnSync(process.execPath, ['tools/desk-check/module.mjs',file], { cwd:root, timeout:20000, encoding:'utf8' });
    assert.ifError(run.error);
    assert.equal(run.status, expected ? 0 : 1, run.stdout + run.stderr);
    assert.match(run.stdout, expected ? /ACCEPTED/ : /nesting/);
    assert.equal(run.stderr, '');
  }
});

test('the change-list budget rejects before parsing or querying repository data', () => {
  const result = evaluateGate({ nameStatus: ' '.repeat(4097) });
  assert.equal(result.ok, false);
  assert.match(result.reason, /too large to verify/);
});

test('a vacant creator berth still requires a contributor work item for a CI addition', t => {
  const dir = mkdtempSync(join(root, '.seed-test-'));
  t.after(() => rmSync(dir, { recursive:true, force:true }));
  const seed = readFileSync(join(root, 'modules/m001.json'), 'utf8');
  assert.match(evaluateModule(seed, { id:'m001', dir }).reason, /creator seed/);
  assert.ok(evaluateModule(seed, { id:'m001', local:true }).ok);
});

test('local CLI checks the owner executable bit like the contribution gate', t => {
  const dir = mkdtempSync(join(root, '.local-mode-'));
  t.after(() => rmSync(dir, { recursive:true, force:true }));
  for (const sub of ['tools/desk-check', 'src/station.js', 'desk', 'package.json']) {
    cpSync(join(root,sub), join(dir,sub), { recursive:true });
  }
  mkdirSync(join(dir,'modules'));
  const path = join(dir,'modules/m004.json');
  writeFileSync(path, JSON.stringify(moduleAt()));
  const run = () => spawnSync(process.execPath, [join(dir,'tools/desk-check/local.mjs'),path], { encoding:'utf8', timeout:5000 });
  chmodSync(path,0o644);
  assert.equal(run().status, 0);
  chmodSync(path,0o755);
  const executable = run();
  assert.equal(executable.status, 1, executable.stdout);
  assert.match(executable.stdout, /execut/);
});

test('all four reflections of each actual seed compare equal after repaint and subdivision', () => {
  for (const name of ['m001','m002','m003']) {
    const original = JSON.parse(readFileSync(join(root,'modules',name + '.json')));
    for (const flipSlice of [false,true]) {
      for (const flipLane of [false,true]) {
        const m = structuredClone(original);
        m.id = 'm024';
        m.title = 'Different Name';
        if (flipSlice) m.floor.reverse();
        if (flipLane) m.floor = m.floor.map(row => [...row].reverse().join(''));
        for (const shape of m.shapes) {
          shape.material = 'graphite';
          if (flipSlice) shape.at[0] = 12 - shape.at[0] - shape.size[0];
          if (flipLane) shape.at[1] = 7 - shape.at[1] - shape.size[1];
        }
        const part = m.shapes.find(s => s.size[0] > 1);
        const rest = structuredClone(part);
        part.size[0] = 1;
        rest.at[0]++;
        rest.size[0]--;
        m.shapes.push(rest);
        m.shapes.reverse();
        // Give the candidate the seed's route requirement to isolate the copy rule.
        const spec = { ...tiers[2], minSolidCells:12, minRouteCells:12 };
        const candidate = checkModule(JSON.stringify(m), { expectedId:m.id, spec });
        const base = checkModule(JSON.stringify(original), { expectedId:name, spec });
        assert.ok(base.ok && candidate.ok);
        const existing = [{ id:name, fingerprint:base.fingerprint }];
        const check = () => checkModule(JSON.stringify(m), { expectedId:m.id, spec, existing });
        assert.match(check().reason, new RegExp('copy of ' + name));

        // Distinct occupancy is allowed. Add a connected side slab with clear headroom.
        let changed = false;
        for (let s=1; s<=10 && !changed; s++) {
          for (let lane=0; lane<7 && !changed; lane++) {
            const row = m.floor[s];
            if (row[lane] !== '.') continue;
            m.floor[s] = row.slice(0,lane) + '#' + row.slice(lane+1);
            if (judge(m,m.id,spec)) changed = true;
            else m.floor[s] = row;
          }
        }
        assert.ok(changed);
        assert.ok(check().ok);
      }
    }
  }
});

test('a full-byte, full-shape berth with 32 padded base modules finishes within budget', t => {
  const dir = mkdtempSync(join(root, '.timing-'));
  t.after(() => rmSync(dir, { recursive:true, force:true }));
  const existing = join(dir,'modules');
  mkdirSync(existing);
  // Use in-tree witness generation, so this also runs in a fresh checkout
  // where ignored witness files have never been produced.
  const floor = deckRows(5,2,9);
  const shapes = [box([1,0,2],[10,7,2])];
  for (let s=1; s<=10; s++) {
    for (const run of floor[s].matchAll(/\.+/g)) shapes.push(box([s,run.index,0],[1,run[0].length,2]));
  }
  while (shapes.length < 24) {
    const p = shapes.find(shape => shape.size[0] > 1);
    const another = structuredClone(p);
    p.size[0]--;
    another.at[0] += p.size[0];
    another.size[0] = 1;
    shapes.push(another);
  }
  const m = { ...moduleAt(floor, shapes), id:'m024' };
  const bytes = Buffer.from(JSON.stringify(m).padEnd(32768));
  const independent = judge(m,m.id,tiers[2]);
  assert.equal(independent.solidCells,252);
  assert.equal(independent.shapes,24);
  for (const id of ['m001','m002','m003']) {
    const seed = readFileSync(join(root,'modules',id+'.json'),'utf8');
    writeFileSync(join(existing,id+'.json'),seed.padEnd(32768));
  }
  for (const [i,item] of makeItems().entries()) {
    if (item.item_id === m.id) continue;
    const text = JSON.stringify(makeWitness(item,i%10));
    writeFileSync(join(existing,item.item_id+'.json'),text.padEnd(32768));
  }
  writeFileSync(join(dir,'submission.json'),bytes);
  const gate = join(dir,'gate.json');
  writeFileSync(gate, JSON.stringify({ kind:'add', item_id:m.id, path:'modules/m024.json', file:'submission.json',
    bytes:bytes.length, sha256:createHash('sha256').update(bytes).digest('hex') }));
  const start = performance.now();
  const run = spawnSync(process.execPath, ['tools/desk-check/module.mjs','--gate',gate,'--existing',existing,'--out',dir],
    { cwd:root, encoding:'utf8', timeout:20000 });
  const elapsed = performance.now()-start;
  assert.ifError(run.error);
  assert.equal(run.status,0,run.stdout+run.stderr);
  assert.deepEqual(JSON.parse(readFileSync(join(dir,'verdict.json'))).stats,independent);
  assert.ok(elapsed < 20000);
  t.diagnostic('full module CLI including startup: ' + elapsed.toFixed(1) + ' ms');
});

test('both ends of the coordinate grid, full deck and separately anchored components', () => {
  const floor = [end,...Array(10).fill('#######'),end];
  const shapes = [box([1,0,2],[1,7,2]), box([10,0,2],[1,7,2])];
  const m = moduleAt(floor,shapes);
  for (const id of ['m001','m060']) {
    const candidate = { ...m, id };
    assert.equal(compare(candidate, tiers[0], 'outermost berth').floorCells,72);
  }
  for (const id of ['m000','m061','m01','M001']) {
    assert.equal(compare({ ...m,id },tiers[0],'invalid berth'),null);
  }
  for (const count of [11,13]) assert.equal(compare({ ...m, floor:Array(count).fill(end) },tiers[0],'row count'),null);
  for (const width of [6,8]) {
    const bad = structuredClone(m);
    bad.floor[1] = '#'.repeat(width);
    assert.equal(compare(bad,tiers[0],'row width'),null);
  }
  for (const axis of [0,1,2]) {
    const maximum = [10,6,3][axis];
    for (const lo of [-1,maximum+1,Number.MAX_SAFE_INTEGER]) {
      const bad = structuredClone(m);
      bad.shapes[0].at[axis] = lo;
      assert.equal(compare(bad,tiers[0],'box origin'),null);
    }
    for (const size of [0,-1,Number.MAX_SAFE_INTEGER]) {
      const bad = structuredClone(m);
      bad.shapes[0].size[axis] = size;
      assert.equal(compare(bad,tiers[0],'box size'),null);
    }
  }
  const lower = moduleAt(deckRows(3,1,10),[box([1,0,0],[10,3,4])]);
  assert.ok(compare(lower,tiers[0],'lowest solid, full depth and length'));
});

test('gate CLI rejects oversized change metadata before any repository query', t => {
  const dir = mkdtempSync(join(root, '.change-list-'));
  t.after(() => rmSync(dir,{recursive:true,force:true}));
  const path = join(dir,'changes');
  writeFileSync(path,Buffer.alloc(4097,32));
  const run = spawnSync(process.execPath,['tools/desk-check/gate.mjs','--out',dir,'--project','desk/project.json',
    '--name-status',path,'--repo',dir],{cwd:root,encoding:'utf8',timeout:5000,env:{PATH:''}});
  assert.ifError(run.error);
  assert.equal(run.status,1);
  assert.match(run.stdout,/too large to verify/);
  assert.equal(JSON.parse(readFileSync(join(dir,'verdict.json'))).accepted,false);
});

// Compare two module descriptions at corresponding physical cells. This
// uses direct interval membership and never builds or sorts a canonical key.
function sameLayout(a, b) {
  const covers = (rectangles, point) => rectangles.some(rect =>
    rect.every(([lo, hi], axis) => lo <= point[axis] && point[axis] < hi));
  const left = a.shapes.map(intervals);
  const right = b.shapes.map(intervals);
  for (const reverse of [false, true]) {
    for (const mirror of [false, true]) {
      let equal = true;
      for (let slice = 0; slice < 12 && equal; slice++) {
        for (let lane = 0; lane < 7 && equal; lane++) {
          const s = reverse ? 11 - slice : slice;
          const r = mirror ? 6 - lane : lane;
          equal = a.floor[slice][lane] === b.floor[s][r];
          for (let level = 0; level < 4 && equal; level++) {
            equal = covers(left, [slice, lane, level]) === covers(right, [s, r, level]);
          }
        }
      }
      if (equal) return true;
    }
  }
  return false;
}

test('independent copy decisions agree for 600 generated pairs', t => {
  let copies = 0;
  for (let i = 0; i < 600; i++) {
    const floor = Array(12).fill(end);
    // Ten independent side rooms, each directly connected to the passage.
    for (let s = 1; s <= 10; s++) {
      if (i & (1 << (s - 1))) floor[s] = '..##...';
    }
    const base = moduleAt(floor);
    const candidate = structuredClone(base);
    candidate.id = 'm005';
    candidate.shapes = [box([1,2,2], [4,2,1], 'amber'), box([5,2,2], [2,2,1], 'iris')];
    if (i % 2) candidate.shapes[1].size[0]++;
    if (i & 2) {
      candidate.floor.reverse();
      for (const part of candidate.shapes) part.at[0] = 12 - part.at[0] - part.size[0];
    }
    if (i & 4) {
      candidate.floor = candidate.floor.map(row => [...row].reverse().join(''));
      for (const part of candidate.shapes) part.at[1] = 7 - part.at[1] - part.size[1];
    }
    const expected = judge(candidate, candidate.id, tiers[0]);
    assert.ok(expected, 'all comparison candidates must pass geometry');
    const duplicate = sameLayout(base, candidate);
    if (duplicate) copies++;
    const original = checkModule(JSON.stringify(base), { expectedId:base.id, spec:tiers[0] });
    assert.ok(original.ok);
    const actual = checkModule(JSON.stringify(candidate), { expectedId:candidate.id, spec:tiers[0],
      existing:[{id:base.id, fingerprint:original.fingerprint}] });
    assert.equal(actual.ok, !duplicate, 'copy comparison ' + i);
    if (duplicate) assert.match(actual.reason, /copy/);
    else assert.deepEqual(actual.stats, expected);
  }
  assert.equal(copies, 300);
  t.diagnostic(copies + ' copies rejected, ' + (600-copies) + ' distinct pairs accepted');
});
