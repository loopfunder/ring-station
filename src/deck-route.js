import { CENTER } from './station.js';

// Walk the shortest connected deck passage from the entrance to the exit flange.
export function deckRoute(floor) {
  const queue = [[0, CENTER]];
  const parent = new Map([[String(queue[0]), null]]);
  for (let i = 0; i < queue.length; i++) {
    const cell = queue[i];
    const [s, r] = cell;
    if (s === floor.length - 1 && r === CENTER) {
      const route = [];
      for (let p = cell; p; p = parent.get(String(p))) route.push(p);
      return route.reverse();
    }
    for (const next of [[s + 1,r], [s,r + 1], [s,r - 1], [s - 1,r]]) {
      if (floor[next[0]]?.[next[1]] !== '#' || parent.has(String(next))) continue;
      parent.set(String(next), cell);
      queue.push(next);
    }
  }
  return [];
}
