import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import test from 'node:test';
import { catalogueSpec, checkModule, loadSpec } from '../tools/desk-check/module.mjs';
import * as items from '../tools/desk-check/make-items.mjs';
import * as proofs from '../tools/desk-check/make-witnesses.mjs';

test('30 generated items have a unique passing proof, with stronger minimums in each tier', () => {
  const entries = items.makeItems();
  assert.equal(entries.length, 30);
  assert.deepEqual(entries.map((item) => item.points), [...Array(10).fill(1), ...Array(10).fill(3), ...Array(10).fill(6)]);
  assert.deepEqual(entries.map((item) => item.item_id), Array.from({ length: 30 }, (_, i) => 'm' + String(i + 4).padStart(3, '0')));
  assert.deepEqual(readdirSync(new URL('../desk/items/', import.meta.url)).sort(), entries.map((item) => item.item_id + '.json'));
  const seen = [];
  for (const id of ['m001', 'm002', 'm003', 'm060']) {
    const text = readFileSync(new URL('../modules/' + id + '.json', import.meta.url), 'utf8');
    const spec = id === 'm003' ? catalogueSpec(text, id) : loadSpec(id);
    const result = checkModule(text, { expectedId: id, spec, existing: seen });
    assert.equal(result.ok, true, `${id}: ${result.reason}`);
    seen.push({ id, fingerprint: result.fingerprint, minDistance: spec.minDistance });
  }
  for (const [i, item] of entries.entries()) {
    const actual = JSON.parse(readFileSync(new URL(`../desk/items/${item.item_id}.json`, import.meta.url), 'utf8'));
    assert.deepEqual(actual, item);
    assert.deepEqual(loadSpec(item.item_id), item.spec);
    const proof = proofs.makeWitness(item, i % 10);
    const result = checkModule(JSON.stringify(proof), { expectedId: item.item_id, spec: item.spec, existing: seen });
    assert.equal(result.ok, true, `${item.item_id}: ${result.reason}`);
    assert.ok(result.stats.routeCells >= item.spec.minRouteCells);
    seen.push({ id: item.item_id, fingerprint: result.fingerprint, minDistance: item.spec.minDistance });
  }
});

test('the format document identifies the underbuilt warm-up and the desk vocabulary fits its fields', () => {
  const format = readFileSync(new URL('../docs/FORMAT.md', import.meta.url), 'utf8');
  const text = /\x60\x60\x60json\n([\s\S]*?)\n\x60\x60\x60/.exec(format)[1];
  const verdict = checkModule(text, { expectedId: 'm004', spec: loadSpec('m004') });
  assert.equal(verdict.ok, false);
  assert.match(verdict.reason, /at least 32 solid/);

  const words = JSON.parse(readFileSync(new URL('../desk/words.json', import.meta.url), 'utf8'));
  assert.equal(words.slug, 'ring-station');
  assert.equal(words.summary.split('. ').length, 2);
  for (const key of ['title', 'item_one', 'item_many', 'built_one', 'built_many', 'whole_name', 'site_label']) {
    assert.match(words[key], /^[A-Za-z0-9 -]+$/);
    assert.ok(words[key].length <= (key === 'site_label' ? 40 : 30));
  }
});
