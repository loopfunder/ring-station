import assert from 'node:assert/strict';
import test from 'node:test';
import * as checker from '../tools/desk-check/module.mjs';

const easy = { maxShapes: 8, minSolidCells: 12, minRouteCells: 12 };
const outline = () => ({
  id: 'm004',
  title: 'Service Deck',
  floor: Array(12).fill('...#...'),
  shapes: [{ at: [1, 3, 2], size: [6, 1, 2], material: 'alloy' }],
});
const inspect = (data, options = {}) => checker.checkModule(
  typeof data === 'string' ? data : JSON.stringify(data),
  { expectedId: 'm004', spec: easy, ...options },
);

test('a supported roof over two clear cells leaves the flange route open', () => {
  const verdict = inspect(outline());
  assert.equal(verdict.ok, true, verdict.reason);
  assert.deepEqual(verdict.stats, { shapes: 1, solidCells: 12, floorCells: 12, routeCells: 12 });
});

const alter = (fn) => { const entry = outline(); fn(entry); return entry; };
const bad = [
  ['non-object root', () => 'null', /object/],
  ['extra JSON', () => JSON.stringify(outline()) + '{}', /trailing/],
  ['duplicate escaped key', () => JSON.stringify(outline()).replace('"title":', '"titl\\u0065":"First","title":'), /duplicate/],
  ['prototype key', () => '{"__proto__":{},"id":"m004"}', /forbidden/],
  ['oversized input', () => ' '.repeat(32769), /too large to verify/],
  ['deeply nested data', () => '{"x":' + '['.repeat(100) + '0' + ']'.repeat(100) + '}', /too large to verify/],
  ['unclosed string', () => '{"id":"', /unterminated/],
  ['non-integral literal rounding to an integer', () => JSON.stringify(outline()).replace('[1,3,2]', '[1.00000000000000001,3,2]'), /integer/],
  ['underflow literal', () => JSON.stringify(outline()).replace('[1,3,2]', '[1e-400,3,2]'), /integer/],
  ['overflow literal', () => JSON.stringify(outline()).replace('[1,3,2]', '[1e999,3,2]'), /integer/],
  ['long numeric token', () => JSON.stringify(outline()).replace('[1,3,2]', '[' + '2'.repeat(70) + ',3,2]'), /integer|number/],
  ['incorrect slot ID', () => alter((x) => x.id = 'm005'), /file name/],
  ['out of ring ID', () => alter((x) => x.id = 'm061'), /m001.*m060/],
  ['ID containing a newline', () => alter((x) => x.id = 'm004\n'), /m001.*m060/],
  ['missing field', () => alter((x) => delete x.floor), /missing.*floor/],
  ['entry setting its own limits', () => alter((x) => x.spec = easy), /unknown field/],
  ['invalid title', () => alter((x) => x.title = ' '), /title/],
  ['overlong title', () => alter((x) => x.title = 'x'.repeat(61)), /title/],
  ['title with URL', () => alter((x) => x.title = 'https://example.org'), /title/],
  ['title with markup', () => alter((x) => x.title = '<img src=x>'), /title/],
  ['bidi, control, and invisible text', () => alter((x) => x.title = 'A\u202e\u0000\u200bB'), /title/],
  ['unpaired surrogate', () => alter((x) => x.title = 'A\ud800B'), /title/],
  ['wrong floor row count', () => alter((x) => x.floor.pop()), /12 rows/],
  ['wrong floor row width', () => alter((x) => x.floor[3] = '...#....'), /7/],
  ['floor wildcard', () => alter((x) => x.floor[3] = '...*...'), /# and \./],
  ['missing flange floor', () => alter((x) => x.floor[0] = '.......'), /flange/],
  ['extra floor at the far flange', () => alter((x) => x.floor[11] = '...##..'), /flange/],
  ['shape count zero', () => alter((x) => x.shapes = []), /1.*8 shapes/],
  ['shape count over base budget', () => alter((x) => x.shapes = Array(9).fill(x.shapes[0])), /1.*8 shapes/],
  ['non-object shape', () => alter((x) => x.shapes = [null]), /shape 1.*object/],
  ['unknown shape field', () => alter((x) => x.shapes[0].rotate = 45), /unknown field/],
  ['missing shape field', () => alter((x) => delete x.shapes[0].material), /missing.*material/],
  ['unlisted material', () => alter((x) => x.shapes[0].material = 'constructor'), /material/],
  ['numeric string', () => alter((x) => x.shapes[0].at[0] = '2'), /integer/],
  ['wrong tuple size', () => alter((x) => x.shapes[0].at.push(0)), /3.*integer/],
  ['zero dimensions', () => alter((x) => x.shapes[0].size[0] = 0), /positive/],
  ['negative dimensions', () => alter((x) => x.shapes[0].size[1] = -1), /positive/],
  ['unsafe dimensions', () => alter((x) => x.shapes[0].size[0] = 9007199254740992), /safe integer/],
  ['overshoot flange A', () => alter((x) => x.shapes[0].at[0] = -1), /envelope/],
  ['overshoot flange B', () => alter((x) => x.shapes[0].size[0] = 12), /envelope/],
  ['outside inner radius', () => alter((x) => x.shapes[0].at[1] = -1), /envelope/],
  ['outside outer radius', () => alter((x) => x.shapes[0].size[1] = 5), /envelope/],
  ['below module floor', () => alter((x) => x.shapes[0].at[2] = -1), /envelope/],
  ['above module ceiling', () => alter((x) => x.shapes[0].size[2] = 3), /envelope/],
  ['interference at flange A', () => alter((x) => x.shapes[0].at[0] = 0), /flange/],
  ['interference at flange B', () => alter((x) => x.shapes[0].at[0] = 6), /flange/],
  ['blocks the deck', () => alter((x) => x.shapes[0].at[2] = 0), /headroom/],
  ['blocks the upper half of headroom', () => alter((x) => x.shapes[0].at[2] = 1), /headroom/],
  ['a repeated box', () => alter((x) => x.shapes.push({ ...x.shapes[0], material: 'ice' })), /overlap/],
  ['partial overlap hidden by paint', () => alter((x) => x.shapes.push({ at: [3, 3, 3], size: [2, 1, 1], material: 'ice' })), /overlap/],
  ['insufficient matter', () => alter((x) => x.shapes[0].size[0] = 5), /at least 12 solid/],
  ['unsupported roof', () => alter((x) => x.shapes[0].at[1] = 1), /attach|support/],
  ['corner contact cannot support a box', () => alter((x) => x.shapes.push({ at: [7, 4, 3], size: [1, 1, 1], material: 'ice' })), /attach|support/],
  ['a gap in the walkway', () => alter((x) => x.floor[4] = '.......'), /connect.*flange/i],
  ['a diagonal bridge', () => alter((x) => x.floor[4] = '....#..'), /connect.*flange/i],
  ['an unreachable spare floor square', () => alter((x) => x.floor[4] = '#..#...'), /all floor/],
];

for (const [name, make, reason] of bad) {
  test(`rejects ${name}`, () => {
    const verdict = inspect(make());
    assert.equal(verdict.ok, false);
    assert.match(verdict.reason, reason);
  });
}

test('a meandering branch cannot inflate the shortest flange route', () => {
  const data = alter((entry) => entry.floor[7] = '...###.');
  const verdict = inspect(data, { spec: { ...easy, minRouteCells: 14 } });
  assert.match(verdict.reason, /shortest.*12.*14/);
});

test('copy detection ignores paint, names, box partition, ordering, and both reflections', () => {
  const merged = alter((entry) => {
    entry.id = 'm001';
    entry.floor[3] = '...##..';
    entry.shapes[0].at[0] = 1;
  });
  const original = inspect(merged, { expectedId: 'm001' });
  assert.equal(original.ok, true, original.reason);
  const originalBoxes = [
    { at: [1, 3, 2], size: [2, 1, 2], material: 'cobalt' },
    { at: [3, 3, 2], size: [4, 1, 2], material: 'ice' },
  ];
  for (const endSwap of [false, true]) {
    for (const lateralMirror of [false, true]) {
      const data = { ...outline(), floor: [...merged.floor], shapes: structuredClone(originalBoxes).reverse() };
      if (endSwap) {
        data.floor.reverse();
        for (const box of data.shapes) box.at[0] = 12 - box.at[0] - box.size[0];
      }
      if (lateralMirror) {
        data.floor = data.floor.map((row) => [...row].reverse().join(''));
        for (const box of data.shapes) box.at[1] = 7 - box.at[1] - box.size[1];
      }
      const result = inspect(data, { existing: [{ id: 'm001', fingerprint: original.fingerprint }] });
      assert.match(result.reason, /copy of m001/);
    }
  }
  const distinct = { ...merged, id: 'm004', floor: [...merged.floor] };
  distinct.floor[4] = '...##..';
  assert.equal(inspect(distinct, { existing: [{ id: 'm001', fingerprint: original.fingerprint }] }).ok, true);
});

// Independent corridor oracle. Enumerate candidate squares, subtract box
// intersections directly, then repeatedly relax every adjacent pair.
function oracle(rows, shapes) {
  const nodes = [];
  for (const [s, row] of rows.entries()) {
    for (const [r, mark] of [...row].entries()) {
      if (mark !== '#') continue;
      const blocked = shapes.some(({ at: [x, z, y], size: [w, d, h] }) =>
        x <= s && s < x + w && z <= r && r < z + d && y < 2 && y + h > 0);
      if (blocked) return { ok: false };
      nodes.push({ s, r, length: s === 0 ? 1 : Infinity });
    }
  }
  for (const unused of nodes) {
    for (const a of nodes) {
      for (const b of nodes) {
        if (Math.abs(a.s - b.s) + Math.abs(a.r - b.r) === 1) {
          a.length = Math.min(a.length, b.length + 1);
        }
      }
    }
  }
  if (nodes.some((node) => !Number.isFinite(node.length))) return { ok: false };
  return { ok: true, length: nodes.find((node) => node.s === 11).length };
}

test('corridor agrees with exhaustive relaxation on 600 generated cases', () => {
  let state = 42;
  const next = (n) => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return (state >>> 16) % n;
  };
  let accepted = 0;
  let rejected = 0;
  for (let n = 0; n < 600; n++) {
    const entry = outline();
    if (n % 3 === 0) {
      // Layouts with a mandatory two-step detour and room for connected side branches.
      for (let s = 2; s <= 9; s++) entry.floor[s] = s === 2 || s === 9 ? '...##..' : '....#..';
      for (let s = 3; s < 9; s++) if (next(2)) entry.floor[s] = '....##.';
    } else {
      for (let s = 1; s <= 10; s++) {
        const cells = [...entry.floor[s]];
        for (let r = 0; r <= 6; r++) {
          if (next(10) < 2) cells[r] = cells[r] === '#' ? '.' : '#';
        }
        entry.floor[s] = cells.join('');
      }
    }
    if (n % 5 === 0) entry.shapes.push({ at: [1, 2, 0], size: [1, 1, 1], material: 'jade' });
    const expected = oracle(entry.floor, entry.shapes);
    const result = inspect(entry);
    assert.equal(result.ok, expected.ok, `case ${n}: ${entry.floor.join('/')} ${result.reason}`);
    if (expected.ok) {
      accepted++;
      assert.equal(result.stats.routeCells, expected.length, `case ${n}`);
    } else {
      rejected++;
    }
  }
  assert.ok(accepted > 30 && rejected > 30, `${accepted} accepted, ${rejected} rejected`);
});

// Independent solid oracle treats an input as intervals, not a voxel map.
// Boxes meet by a face when one pair of bounds touches and the other two
// intervals intersect with positive extent. Propagate support from the frames.
function solidOracle(data) {
  const intervals = ({ at, size }) => at.map((start, i) => [start, start + size[i]]);
  const overlap = ([a, b], [c, d]) => Math.min(b, d) - Math.max(a, c);
  const boxes = data.shapes.map(intervals);
  const frames = [0, 11].flatMap((s) => [
    [[s, s + 1], [2, 3], [-1, 3]],
    [[s, s + 1], [3, 4], [2, 3]],
    [[s, s + 1], [4, 5], [-1, 3]],
  ]);
  for (const [i, box] of boxes.entries()) {
    if (boxes.slice(0, i).some((other) => box.every((axis, j) => overlap(axis, other[j]) > 0))) return false;
  }
  if (!oracle(data.floor, data.shapes).ok) return false;
  const attached = [...frames];
  for (const unused of boxes) {
    for (const box of boxes) {
      if (attached.includes(box)) continue;
      if (attached.some((other) => {
        const widths = box.map((axis, i) => overlap(axis, other[i]));
        return widths.every((width) => width >= 0) && widths.filter((width) => width === 0).length === 1;
      })) attached.push(box);
    }
  }
  return attached.length === frames.length + boxes.length;
}

test('solid cell verdicts agree with interval intersection and face attachment on 420 generated cases', () => {
  let accepted = 0;
  let rejected = 0;
  for (let n = 0; n < 420; n++) {
    const data = outline();
    const slice = 1 + (n % 10);
    const lane = Math.floor(n / 10) % 7;
    const height = Math.floor(n / 70) % 4;
    data.shapes.push({ at: [slice, lane, height], size: [Math.min(11 - slice, 1 + (n % 3)), 1, 1], material: 'ice' });
    if (n % 2 === 0) {
      data.shapes.push({ at: [1, 2, 0], size: [Math.min(10, 1 + n % 11), 1, 2], material: 'graphite' });
    }
    const expected = solidOracle(data);
    const result = inspect(data);
    assert.equal(result.ok, expected, `case ${n}: ${result.reason}`);
    if (expected) accepted++;
    else rejected++;
  }
  assert.ok(accepted > 30 && rejected > 30, `${accepted} accepted, ${rejected} rejected`);
});
