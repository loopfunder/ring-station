import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {openBerths} from '../src/catalogue.js';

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
    assert.ok(body.children.some(child => child.textContent?.includes(slot.effort.minutes+' min')));
  }
});
