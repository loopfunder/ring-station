import { existsSync, readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import test from 'node:test';
import { makeItems } from '../tools/desk-check/make-items.mjs';
import { buildModulesIndex } from '../tools/registry/registry-format.mjs';

const root = new URL('../', import.meta.url);
const read = path => readFileSync(new URL(path, root), 'utf8');

// Only implement the DOM surfaces used by the static viewer. Null drawing
// contexts exercise the text-and-image catalogue on a graphics-free device.
class Element extends EventTarget {
  constructor(tag) { super(); this.tag = tag; }
  children = [];
  attributes = new Map();
  dataset = {};
  classList = {add() {}, toggle() {}};
  toggleAttribute(name, enabled) { if (enabled) this.setAttribute(name,''); else this.removeAttribute(name); }
  textContent = '';
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  setAttribute(name, value) { this.attributes.set(name, value); }
  removeAttribute(name) { this.attributes.delete(name); }
  getContext() { return null; }
  focus() {}
  scrollIntoView() {}
  get text() { return this.textContent + this.children.map(child => typeof child === 'string' ? child : child.text).join(' '); }
}

test('the catalogue opens every installed record and presents the illustrated briefs', async t => {
  const html = read('index.html');
  const elements = new Map([...html.matchAll(/<(\w+)[^>]*? id="([^"]+)"/g)].map(m => [m[2], new Element(m[1])]));
  const document = new Element('document');
  const deskUrl = /class="contribute" href="([^"]+)"/.exec(html)[1];
  Object.assign(document, {
    getElementById: id => elements.get(id), createElement: tag => new Element(tag),
    createElementNS: (_,tag) => new Element(tag), createTextNode: text => text, documentElement: new Element('html'),
    querySelector: selector => selector === '.contribute' ? { href: deskUrl } : new Element('nav')
  });
  const index = existsSync(new URL('modules/index.json',root)) ? JSON.parse(read('modules/index.json')) :
    buildModulesIndex(['m001','m002','m003','m060'].map(id => ({ file: id + '.json', text: read('modules/' + id + '.json') }))).index;
  index.open ??= makeItems().map(item => ({ id: item.item_id, title: item.title, ...item.detail }));
  const response = path => path.startsWith('https:') ? {live:[], events:[], cursor:'0'} : path.includes('index.json') ? index : JSON.parse(read(path));
  const window = new Element('window');
  const location = { hash: '' };
  for (const [key, value] of Object.entries({ document, window, location, matchMedia: () => new Element('media'),
    fetch: async path => ({ ok: true, json: async () => response(path) }) })) {
    const previous = Object.getOwnPropertyDescriptor(globalThis, key);
    Object.defineProperty(globalThis, key, { value, configurable: true });
    t.after(() => { if (previous) Object.defineProperty(globalThis, key, previous); else delete globalThis[key]; });
  }
  await import('../src/main.js');
  for (let i = 0; i < 100 && !elements.get('progress').dataset.ready; i++) {
    await new Promise(resolve => setTimeout(resolve, 5));
  }
  window.dispatchEvent(new Event('pagehide'));
  const cards = elements.get('slot-grid').children;
  assert.equal(cards.length, index.open.length);
  for (const [i, slot] of index.open.entries()) {
    const [image, body] = cards[i].children;
    assert.equal(image.src, './' + slot.preview);
    assert.equal(body.children.at(-1).href, deskUrl+'?claim='+slot.id);
    assert.equal(body.children.at(-1).textContent, 'Claim this spot');
    for (const text of [slot.summary, slot.tier, String(slot.effort.minutes), slot.effort.why, ...slot.needs]) {
      assert.ok(body.text.includes(text), slot.id + ' missing ' + text);
    }
  }
  const links = elements.get('modules').children.map(li => li.children[0]);
  for (const entry of index.modules) {
    location.hash = '#' + entry.id;
    window.dispatchEvent(new Event('hashchange'));
    assert.equal(elements.get('scene-title').textContent, entry.title);
    assert.equal(elements.get('stat-route').textContent, String(entry.routeCells));
    const expectedCredit = entry.author ? 'By ' + (entry.author.startsWith('~') ? '' : '@') + entry.author : 'Author unavailable';
    assert.equal(elements.get('detail-author').textContent, expectedCredit);
    assert.ok(elements.get('design-note').textContent.includes('flanges'));
    assert.ok(elements.get('materials').children.length);
    const active = links.find(link => link.attributes.has('aria-current'));
    assert.equal(active.children[1].children[2].textContent, expectedCredit);
    // A lit render first; a module without one yet keeps its hull and deck plan.
    const thumb = active.children[0];
    assert.equal(thumb.src, './thumbs/render/' + entry.id + '.webp');
    thumb.dispatchEvent(new Event('error'));
    assert.equal(thumb.src, './thumbs/' + entry.id + '.svg');
    thumb.dispatchEvent(new Event('error'));
    assert.equal(thumb.src, './thumbs/' + entry.id + '.svg', 'a missing plan does not loop');
  }
  for (const line of elements.get('activity-list').children) {
    const entry = index.modules.find(row=>line.text.includes(row.title));
    if (entry?.author) {
      const formatted = entry.author.startsWith('~') ? entry.author : '@'+entry.author;
      assert.ok(line.text.includes('Placed by '+formatted), line.text);
    }
  }
  assert.ok(html.includes('Your name on a Ring Station module'));
});
