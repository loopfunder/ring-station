import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { CENTER, LANES, SLICES } from '../../src/station.js';
import { checkModule, evaluateModule } from './module.mjs';
import { makeItems } from './make-items.mjs';

const branchRows = [2, 4, 5, 6, 7];
const branchPairs = branchRows.flatMap((row, i) => branchRows.slice(i + 1).map((other) => [row, other]));
const accents = ['cobalt', 'copper', 'jade', 'iris', 'amber'];

export function makeWitness(item, variation) {
  const turn = item.points / 10 - 1;
  const lane = CENTER + turn;
  const branches = branchPairs[variation];
  const floor = Array.from({ length: SLICES }, (_, s) => {
    const row = Array(LANES).fill('.');
    if (s < 2 || s > 9) row[CENTER] = '#';
    else row[lane] = '#';
    if (s === 2 || s === 9) row.fill('#', CENTER, lane + 1);
    if (branches.includes(s)) row[lane + 1] = '#';
    return row.join('');
  });
  const shapes = [{
    at: [1, 3 - turn, 2], size: [6 + turn, 1 + turn * 2, turn === 0 ? 2 : 1], material: accents[variation % accents.length],
  }];
  if (turn > 0) {
    shapes.push({ at: [3, 3 - turn, 3], size: [2 + turn, 1 + turn * 2, 1], material: 'alloy' });
  }
  return { id: item.item_id, title: item.title, floor, shapes };
}

function main() {
  const existing = [];
  for (const id of ['m001', 'm002', 'm003']) {
    const text = readFileSync(new URL(`../../modules/${id}.json`, import.meta.url), 'utf8');
    const result = evaluateModule(text, { id, local: true });
    if (!result.ok) throw new Error(`${id}: ${result.reason}`);
    existing.push({ id, fingerprint: result.fingerprint });
  }
  const proofs = makeItems().map((item, i) => {
    const data = makeWitness(item, i % 10);
    const text = `${JSON.stringify(data, null, 2)}\n`;
    const result = checkModule(text, { expectedId: data.id, spec: item.spec, existing });
    if (!result.ok) throw new Error(`${data.id}: ${result.reason}`);
    existing.push({ id: data.id, fingerprint: result.fingerprint });
    return { id: data.id, text };
  });
  const dir = new URL('../../witnesses/', import.meta.url);
  mkdirSync(dir, { recursive: true });
  for (const { id, text } of proofs) writeFileSync(new URL(`${id}.json`, dir), text);
  console.log(`${proofs.length} distinct passing witnesses`);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main();
