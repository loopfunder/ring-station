import test from 'node:test';
import assert from 'node:assert/strict';
import { declutterPlates } from '../src/plate-layout.js';

test('overlapping labels: the nearest one shows, the selected one always shows', () => {
  const plates = [
    { id: 'far', x: 100, y: 100, w: 120, h: 30, depth: 0.9 },
    { id: 'near', x: 110, y: 104, w: 120, h: 30, depth: 0.2 },
    { id: 'apart', x: 400, y: 100, w: 120, h: 30, depth: 0.95 },
  ];
  assert.deepEqual([...declutterPlates(plates)].sort(), ['apart', 'near']);
  plates[0].pinned = true;
  assert.deepEqual([...declutterPlates(plates)].sort(), ['apart', 'far']);
  assert.equal(declutterPlates([]).size, 0);
  const stack = Array.from({ length: 30 }, (_, i) => ({ id: `p${i}`, x: 200 + i, y: 200, w: 140, h: 34, depth: i }));
  assert.deepEqual([...declutterPlates(stack)], ['p0']);
});

test('overview distance grows as the viewport narrows and always contains the ring', async () => {
  const { overviewDistance, RING_RADIUS } = await import('../src/ring-grid.js');
  const wide = overviewDistance(16 / 9);
  const phone = overviewDistance(390 / 380);
  const tall = overviewDistance(0.5);
  assert.ok(wide > RING_RADIUS * 2 && wide < 700);
  assert.ok(phone >= wide && tall > phone);
  const tanV = Math.tan((42 * Math.PI) / 360);
  for (const aspect of [0.5, 0.87, 1.6, 2.4]) {
    const d = overviewDistance(aspect);
    assert.ok((RING_RADIUS + 16) / d <= tanV * aspect, `ring width fits at aspect ${aspect}`);
  }
  assert.ok(Number.isFinite(overviewDistance(NaN)));
});
