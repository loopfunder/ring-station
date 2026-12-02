import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {openBerths} from '../src/catalogue.js';
import {readPublished} from '../src/activity.js';

class Element {
  children = [];
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
}
test('each available berth links directly to its reservation card with its published estimate', t => {
  const slots = ['m004','m014','m024'].map(id => {
    const {title, detail} = JSON.parse(readFileSync(new URL('../desk/items/'+id+'.json', import.meta.url)));
    return {id, title, ...detail};
  });
  globalThis.document = {createElement: () => new Element()};
  t.after(() => { delete globalThis.document; });
  const list = new Element();
  const board = 'https://loopfunder.com/help-build/ring-station';
  openBerths(list, slots, board);
  for (const [i, card] of list.children.entries()) {
    const body = card.children[1];
    const slot = slots[i];
    const claim = body.children.find(child => child.href);
    assert.equal(claim.href, board+'?claim='+slot.id);
    assert.equal(claim.textContent, 'Claim this spot');
    assert.ok(body.children.some(child => child.textContent?.includes(slot.tier)));
    assert.equal(body.children.find(child=>child.className==='budget')?.textContent, slot.effort.minutes+' min estimated · '+slot.effort.model+' effort');
  }
});

test('an estimate uses only the effort data supplied on a published berth', async t => {
  globalThis.document = {createElement: () => new Element()};
  t.after(() => { delete globalThis.document; });
  const cases = [
    [{minutes:9}, '9 min estimated'],
    [{model:'heavy'}, 'heavy effort'],
    [{minutes:12,model:'other'}, '12 min estimated'],
    [undefined, undefined],
  ];
  const open = cases.map(([effort],i) => ({id:'m00'+(i+4),title:'Service berth',tier:'starter',needs:[],effort}));
  const get = async () => ({ok:true, json:async () => ({modules:[],open,briefs:open})});
  const data = await readPublished(get);
  assert.equal(data.slots.length,cases.length);
  assert.equal(data.briefs.length,cases.length);
  const list = new Element();
  openBerths(list,data.slots,'https://loopfunder.com/help-build/ring-station');
  for (const [i,card] of list.children.entries()) {
    const parts = card.children[1].children;
    assert.equal(parts.find(child=>child.className==='budget')?.textContent,cases[i][1]);
    assert.ok(parts.some(child=>child.href?.endsWith('?claim='+open[i].id)));
  }
});
