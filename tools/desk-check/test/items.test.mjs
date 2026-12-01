// The desk files in this repository must load into the desk server as-is:
// same field names and limits as the server's work_items table.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadProject, matchSlot, isSafePath, ITEM_ID_RE } from '../lib/common.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..', '..');
const ITEM_KEYS = ['item_id', 'title', 'brief', 'acceptance', 'slot_path', 'check_kind', 'points', 'depends_on', 'spec', 'detail'].sort();

const project = loadProject(join(ROOT, 'desk', 'project.json'));
const itemsDir = join(ROOT, 'desk', 'items');
const items = readdirSync(itemsDir)
  .filter((f) => f.endsWith('.json'))
  .map((f) => ({ file: f, item: JSON.parse(readFileSync(join(itemsDir, f), 'utf8')) }));

test('project.json is valid and protects the checker', () => {
  for (const p of ['tools/**', '.github/**', 'desk/**', 'package.json']) assert.ok(project.protected.includes(p), p);
});

test('there are example work items', () => {
  assert.equal(items.length, 30);
});

for (const { file, item } of items) {
  test(`item ${file} matches the desk server's fields and limits`, () => {
    assert.deepEqual(Object.keys(item).sort(), ITEM_KEYS);
    const { summary, tier, effort, preview, needs } = item.detail;
    assert.deepEqual(Object.keys(item.detail).sort(), ['effort', 'needs', 'preview', 'summary', 'tier']);
    assert.ok(typeof summary === 'string' && summary.length >= 20 && summary.length <= 600);
    assert.ok(['starter', 'standard', 'showcase'].includes(tier));
    assert.deepEqual(Object.keys(effort).sort(), ['minutes', 'model', 'why']);
    assert.ok(Number.isInteger(effort.minutes) && effort.minutes >= 1 && effort.minutes <= 600);
    assert.ok(['light', 'standard', 'heavy'].includes(effort.model));
    assert.ok(typeof effort.why === 'string' && effort.why.trim().length && effort.why.length <= 200);
    assert.equal(preview, `thumbs/slot-${item.item_id}.svg`);
    assert.ok(Array.isArray(needs) && needs.length >= 1 && needs.length <= 8);
    for (const line of needs) {
      assert.ok(typeof line === 'string' && line.trim().length && line.length <= 120 && !/[\r\n]/.test(line));
    }
    assert.match(item.item_id, ITEM_ID_RE);
    assert.equal(`${item.item_id}.json`, file);
    assert.ok(typeof item.title === 'string' && item.title.length >= 1 && item.title.length <= 120);
    assert.ok(typeof item.brief === 'string' && item.brief.length >= 1 && item.brief.length <= 12000);
    assert.ok(typeof item.acceptance === 'string' && item.acceptance.length >= 1 && item.acceptance.length <= 8000);
    assert.equal(isSafePath(item.slot_path), null);
    assert.ok(!item.slot_path.includes('\\'));
    const slot = matchSlot(project, item.slot_path);
    assert.ok(slot, `slot_path ${item.slot_path} is not inside a slot`);
    assert.equal(slot.itemId, item.item_id, 'the item id must be the one derived from its slot path');
    assert.ok(['auto', 'creator'].includes(item.check_kind));
    assert.ok(Number.isInteger(item.points) && item.points >= 1 && item.points <= 200);
    assert.ok(Array.isArray(item.depends_on));
    for (const dep of item.depends_on) {
      assert.ok(items.some((o) => o.item.item_id === dep), `unknown dependency ${dep}`);
      assert.notEqual(dep, item.item_id);
    }
  });
}

test('slot paths are unique', () => {
  const paths = items.map((i) => i.item.slot_path);
  assert.equal(new Set(paths).size, paths.length);
});

test('the desk commissions ten different designs at each tier', () => {
  const records = items.map(({ item }) => item);
  assert.equal(new Set(records.map(item => item.detail?.summary)).size, records.length);
  for (const [tier, points] of [['starter', 1], ['standard', 3], ['showcase', 6]]) {
    const slots = records.filter(item => item.detail.tier === tier);
    assert.equal(slots.length, 10, tier);
    assert.ok(slots.every(item => item.points === points));
  }
});
