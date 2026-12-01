import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { plate, buildPlates } from '../tools/make-thumbs.mjs';

const data = JSON.parse(readFileSync(new URL('../modules/m001.json', import.meta.url)));
const item = { item_id: 'm004', title: 'Workshop', detail: { tier: 'starter', preview: 'thumbs/slot-m004.svg' } };

test('an installed plate maps the roof and deck separately and responds to either geometry', () => {
  const picture = plate(data);
  assert.match(picture, /HULL/);
  assert.match(picture, /DECK/);
  assert.ok(Buffer.byteLength(picture) < 20000);
  for (const change of [d => { d.floor[4] = '#######'; }, d => { d.shapes[0].material = 'iris'; }]) {
    const copy = structuredClone(data);
    change(copy);
    assert.notEqual(plate(copy), picture);
  }
  assert.equal(plate(data), picture);
});

test('filling and reopening a berth preserve its desk preview URL', () => {
  const installed = { ...data, id: item.item_id };
  const occupied = buildPlates([installed], [item]);
  const empty = buildPlates([], [item], () => installed);
  assert.equal(occupied.get('slot-m004.svg'), occupied.get('m004.svg'));
  assert.match(empty.get('slot-m004.svg'), /STARTER/);
  assert.equal(empty.has('m004.svg'), false);
});

test('commission sketches draw individually composed equipment, including fins and telescope supports', async () => {
  const { studies } = await import('../tools/berth-elevations.mjs');
  assert.equal(Object.keys(studies).length, 27);
  assert.equal(new Set(Object.values(studies).map(study => study.paths.join(' '))).size, 27);
  for (const [id, concept] of Object.entries(studies)) {
    const svg = buildPlates([], [{ ...item, item_id: id }]).get('slot-' + id + '.svg');
    assert.match(svg, /Concept elevation/);
    assert.ok(svg.includes(concept.label));
    for (const d of concept.paths) assert.ok(svg.includes(d));
  }
  assert.match(studies.m029.label, /fins/);
  assert.match(studies.m030.label, /cradle/);
});
