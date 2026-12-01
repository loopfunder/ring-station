// Orthographic plates. Roof colours come from the uppermost solid in each
// column. The companion drawing removes the entire hull to expose the deck.
import { existsSync, mkdirSync, readFileSync, readdirSync, unlinkSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { flangeCells, isModuleId, MATERIALS } from '../src/station.js';
import { studies } from './berth-elevations.mjs';
import { makeWitness } from './desk-check/make-witnesses.mjs';

const ROOT = fileURLToPath(new URL('../', import.meta.url));
const json = path => JSON.parse(readFileSync(path, 'utf8'));

function roofPlan(data) {
  const roof = Array.from({ length: 12 }, () => Array(7).fill(null));
  function deposit(s, r, top, color) {
    if (!roof[s][r] || top > roof[s][r].top) roof[s][r] = { top, color };
  }
  for (const end of [0, 11]) {
    for (const [s, r, y] of flangeCells(end)) deposit(s, r, y, '#c4d8cf');
  }
  for (const { at: [s, r, y], size: [w, d, h], material } of data.shapes) {
    for (let i = s; i < s + w; i++) {
      for (let j = r; j < r + d; j++) deposit(i, j, y + h - 1, MATERIALS[material]);
    }
  }
  return roof;
}

function cells(data, x, hull, ghost) {
  const roof = roofPlan(data);
  const fills = new Map();
  for (let s = 0; s < 12; s++) {
    for (let r = 0; r < 7; r++) {
      const tile = hull && roof[s][r];
      const walk = data.floor[s][r] === '#';
      if (!tile && !walk) continue;
      const color = tile ? tile.color : hull ? '#627364' : '#eac777';
      const opacity = tile ? .64 + .09 * (tile.top + 1) : 1;
      const key = color + ':' + opacity.toFixed(2);
      fills.set(key, (fills.get(key) ?? '') + `M${x + 6*s} ${29 + 6*r}h5.7v5.7h-5.7z`);
    }
  }
  return [...fills].map(([key, d]) => {
    const [color, opacity] = key.split(':');
    return `<path d="${d}" fill="${color}" opacity="${ghost ? .67 * Number(opacity) : opacity}"/>`;
  }).join('');
}

export function plate(data, tier = '', concept = null) {
  const angle = (Number(data.id.slice(1)) - .5) * Math.PI / 30 - Math.PI / 2;
  const x = (148 + 7 * Math.cos(angle)).toFixed(2);
  const y = (13 + 7 * Math.sin(angle)).toFixed(2);
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 86" width="160" height="86" role="img">
<title>${data.title} · ${tier || 'installed module'} · ${concept ? 'concept elevation' : 'hull and deck plans'}</title>
<defs><pattern id="grid" width="6" height="6" patternUnits="userSpaceOnUse"><path d="M0 0H6M0 0V6" stroke="#45594d" stroke-width=".6"/></pattern></defs>
<rect width="160" height="86" rx="3" fill="#21352e"/>
<g fill="#e8ebd9" font-family="monospace"><text x="6" y="16" font-size="11">${data.id.toUpperCase()}</text><text x="44" y="16" font-size="9">${tier.toUpperCase() || 'INSTALLED'}</text></g>
<circle cx="148" cy="13" r="7" fill="none" stroke="#a5b6a6"/><circle cx="${x}" cy="${y}" r="2.6" fill="#f3cd81"/>
${concept ? `<desc>Concept elevation of ${concept.label}</desc>
<rect x="6" y="22" width="148" height="46" fill="url(#grid)"/>
<path d="M10 64H150" stroke="#bacaba" stroke-dasharray="2 2"/>
${concept.paths.map((d, i) => `<path d="${d}" fill="${['#769b90', '#b6cfc1', '#edc27b'][i]}" stroke="#203a31" stroke-width=".65"/>`).join('')}
<text x="6" y="81" fill="#e2e8da" font-family="sans-serif" font-size="9">${concept.label}</text>` : `<path d="M6 29h72v42H6z M82 29h72v42H82z" fill="url(#grid)" stroke="#526956" stroke-width=".5"/>
${cells(data, 6, true, Boolean(tier))}${cells(data, 82, false, Boolean(tier))}
<g fill="#d3ddcd" font-family="monospace" font-size="8"><text x="6" y="81">HULL</text><text x="82" y="81">DECK</text></g>`}</svg>\n`;
}

export function buildPlates(modules, items, study = makeWitness) {
  const plates = new Map(modules.map(data => [data.id + '.svg', plate(data)]));
  for (const item of items) {
    const { item_id: id, detail } = item;
    const installed = plates.get(id + '.svg');
    const concept = studies[id];
    const svg = installed ?? (concept
      ? plate({ id, title: item.title }, detail.tier, concept)
      : plate(study(item), detail.tier));
    plates.set('slot-' + id + '.svg', svg);
  }
  return plates;
}

export function loadItems(root = ROOT) {
  const dir = join(root, 'desk/items');
  return readdirSync(dir).sort().filter(name => name.endsWith('.json')).map(name => json(join(dir, name)));
}

export function writePlates(modules, items, { check = false, root = ROOT } = {}) {
  const dir = join(root, 'thumbs');
  if (!check) mkdirSync(dir, { recursive: true });
  const plates = buildPlates(modules, items);
  for (const [file, svg] of plates) {
    if (Buffer.byteLength(svg) >= 20000) throw new Error(file + ' exceeds the plate budget');
    const path = join(dir, file);
    if (existsSync(path) && readFileSync(path, 'utf8') === svg) continue;
    if (check) throw new Error(file + ' needs regeneration');
    writeFileSync(path, svg);
  }
  for (const name of readdirSync(dir)) {
    if (/^(slot-)?m\d{3}\.svg$/.test(name) && !plates.has(name)) {
      if (check) throw new Error(name + ' is obsolete');
      unlinkSync(join(dir, name));
    }
  }
}

if (import.meta.main) {
  const dir = join(ROOT, 'modules');
  const files = readdirSync(dir).filter(name => name.endsWith('.json') && isModuleId(name.slice(0, -5)));
  writePlates(files.map(name => json(join(dir, name))), loadItems(), { check: process.argv.includes('--check') });
}
