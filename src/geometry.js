import { BERTHS, SLICES, LANES, HEIGHT, MATERIALS, isModuleId, flangeCells } from './station.js';

export const RADIUS = 150;
export const CELL_SIZE = 1.4;
const TICKS = BERTHS * SLICES;
const HANDLE = /^(?:~)?[a-z0-9](?:[a-z0-9]|-(?=[a-z0-9])){0,38}$/i;
const FLANGE_COLOR = '#adc7d8';
const DECK_COLOR = '#4c7b92';
const ROUTE_COLOR = '#efb469';

export function stationPoint(berth, s, r, y) {
  // Integer tick first, so each adjacent berth and the 360-degree seam use
  // the same angle expression and identical shared vertices.
  const tick = ((berth - 1) * SLICES + s) % TICKS;
  const angle = (tick / TICKS) * Math.PI * 2;
  const radius = RADIUS + (r - LANES / 2) * CELL_SIZE;
  return [radius * Math.cos(angle), CELL_SIZE * y, radius * Math.sin(angle)];
}

export function registryEntries(index) {
  if (!Array.isArray(index?.modules)) return [];
  const accepted = new Map();
  const ranges = { shapes: [1, 24], solidCells: [1, 280], floorCells: [12, 72], routeCells: [12, 72] };
  for (const row of index.modules.slice(0, BERTHS)) {
    const id = row?.id;
    if (!isModuleId(id) || accepted.has(id) || row.file !== `modules/${id}.json`) continue;
    if (typeof row.title !== 'string' || row.title.length < 1 || row.title.length > 60) continue;
    const stats = {};
    for (const [key, [low, high]] of Object.entries(ranges)) {
      if (Number.isInteger(row[key]) && row[key] >= low && row[key] <= high) stats[key] = row[key];
    }
    if (Object.keys(stats).length !== 4 || stats.routeCells > stats.floorCells) continue;
    const author = typeof row.author === 'string' && HANDLE.test(row.author) && !/\s/.test(row.author) ? row.author : null;
    accepted.set(id, { id, file: row.file, title: row.title, author, ...stats });
  }
  return [...accepted.values()].sort((a, b) => a.id.localeCompare(b.id));
}

export function registryHandle(author) {
  if (!author) return '';
  return author.startsWith('~') ? author : '@' + author;
}

export function authorLine(author) {
  return author ? 'By ' + registryHandle(author) : 'Author unavailable';
}

const cellKey = (s, r, y) => `${s},${r},${y}`;
const corners = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]];
const faces = [
  [[-1, 0, 0], [0, 4, 7, 3]], [[1, 0, 0], [1, 2, 6, 5]],
  [[0, -1, 0], [0, 1, 5, 4]], [[0, 1, 0], [3, 7, 6, 2]],
  [[0, 0, -1], [0, 3, 2, 1]], [[0, 0, 1], [4, 5, 6, 7]],
];

// One mesh per module, with internal faces omitted. Only the selected
// module uses cutaway mode, which removes solid cells at height 2 and up.
export function meshModule(data, { cutaway = false, joinedA = false, joinedB = false } = {}) {
  const berth = Number(data.id.slice(1));
  const cells = new Map();
  const fill = (s, r, y, color) => {
    if (cutaway && y >= 2) return;
    cells.set(cellKey(s, r, y), { s, r, y, color });
  };
  for (const s of [0, SLICES - 1]) {
    for (const cell of flangeCells(s)) fill(...cell, FLANGE_COLOR);
  }
  for (let s = 0; s < SLICES; s++) {
    for (let r = 0; r < LANES; r++) {
      if (data.floor[s][r] === '#') fill(s, r, -1, cutaway ? ROUTE_COLOR : DECK_COLOR);
    }
  }
  for (const { at, size, material } of data.shapes) {
    const [s, r, y] = at;
    for (let a = s; a < s + size[0]; a++) {
      for (let b = r; b < r + size[1]; b++) {
        for (let c = y; c < y + size[2]; c++) fill(a, b, c, MATERIALS[material]);
      }
    }
  }
  const positions = [];
  const colors = [];
  for (const { s, r, y, color } of cells.values()) {
    const points = corners.map(([a, b, c]) => stationPoint(berth, s + a, r + b, y + c));
    for (const [[ds, dr, dy], [a, b, c, d]] of faces) {
      if (cells.has(cellKey(s + ds, r + dr, y + dy))) continue;
      // The flange frames and floor openings have identical cross-sections.
      if ((ds === -1 && s === 0 && joinedA) || (ds === 1 && s === SLICES - 1 && joinedB)) continue;
      for (const vertex of [a, b, c, a, c, d]) {
        positions.push(...points[vertex]);
        colors.push(color);
      }
    }
  }
  return { positions, colors };
}

export function isRenderableModule(data, expectedId) {
  if (!data || data.id !== expectedId || !Array.isArray(data.floor) || data.floor.length !== SLICES ||
      data.floor.some((row) => typeof row !== 'string' || row.length !== LANES || /[^#.]/.test(row)) ||
      !Array.isArray(data.shapes) || data.shapes.length < 1 || data.shapes.length > 24) return false;
  return data.shapes.every((shape) => {
    const limits = [SLICES - 1, LANES, HEIGHT];
    return shape && typeof shape.material === 'string' && Object.hasOwn(MATERIALS, shape.material) &&
      Array.isArray(shape.at) && shape.at.length === 3 && Array.isArray(shape.size) && shape.size.length === 3 &&
      limits.every((limit, i) => {
        const a = shape.at[i];
        const size = shape.size[i];
        return Number.isInteger(a) && a >= (i === 0 ? 1 : 0) && a < limit &&
          Number.isInteger(size) && size >= 1 && size <= limit - a;
      });
  });
}
