// Discrete geometry contract shared by the trusted checker and the viewer.
export const BERTHS = 60;
export const SLICES = 12;
export const LANES = 7;
export const HEIGHT = 4;
export const CENTER = 3;
export const MAX_SHAPES = 24;
export const MAX_BYTES = 32768;

export const MATERIALS = Object.freeze({
  alloy: '#c8d5e2',
  graphite: '#455570',
  cobalt: '#5485db',
  ice: '#79e1f0',
  amber: '#f2b661',
  copper: '#bb7562',
  jade: '#73c2a1',
  iris: '#a48de0',
});

export const moduleId = (number) => `m${String(number).padStart(3, '0')}`;
export const isModuleId = (value) => typeof value === 'string' && /^m(?:00[1-9]|0[1-5][0-9]|060)$/.test(value) && value.length === 4;
export const deckIndex = (s, r) => s * LANES + r;
export const solidIndex = (s, r, y) => deckIndex(s, r) * HEIGHT + y;

export function flangeCells(s) {
  return [
    [s, CENTER - 1, -1], [s, CENTER - 1, 0], [s, CENTER - 1, 1], [s, CENTER - 1, 2],
    [s, CENTER, 2],
    [s, CENTER + 1, -1], [s, CENTER + 1, 0], [s, CENTER + 1, 1], [s, CENTER + 1, 2],
  ];
}
