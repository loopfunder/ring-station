import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { deckRoute } from '../src/deck-route.js';

test('the guided walk traverses connected floor cells between flanges', () => {
  const { floor } = JSON.parse(readFileSync(new URL('../modules/m060.json', import.meta.url)));
  const route = deckRoute(floor);
  assert.equal(route.length, 16);
  assert.deepEqual(route[0], [0, 3]);
  assert.deepEqual(route.at(-1), [11, 3]);
  for (const [i, [s, r]] of route.entries()) {
    assert.equal(floor[s][r], '#');
    if (i) assert.equal(Math.abs(s - route[i-1][0]) + Math.abs(r - route[i-1][1]), 1);
  }
  assert.deepEqual(deckRoute(['...#...', '.......', '...#...']), []);
});
