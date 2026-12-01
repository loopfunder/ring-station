import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import * as view from '../src/geometry.js';
import * as registry from '../tools/registry/build-modules-index.mjs';

const rawModule = (id) => readFileSync(new URL(`../modules/${id}.json`, import.meta.url), 'utf8');

test('all neighboring berths share the exact same end vertices including m060 to m001', () => {
  for (let n = 1; n <= 60; n++) {
    for (let r = 0; r <= 7; r++) {
      for (const y of [-1, 0, 2, 4]) {
        assert.deepEqual(view.stationPoint(n, 12, r, y), view.stationPoint(n % 60 + 1, 0, r, y));
      }
    }
  }
});

test('the surface mesher leaves the end opening and produces an exposed deck in cutaway', () => {
  const module = JSON.parse(rawModule('m001'));
  const mesh = view.meshModule(module);
  const cutaway = view.meshModule(module, { cutaway: true });
  assert.ok(mesh.positions.length > cutaway.positions.length);
  assert.equal(mesh.positions.length % 18, 0);
  assert.equal(mesh.positions.length / 3, mesh.colors.length);
  assert.equal(cutaway.positions.length / 3, cutaway.colors.length);
  assert.ok(mesh.positions.every(Number.isFinite));
  assert.ok(cutaway.positions.every(Number.isFinite));
  const endPoint = view.stationPoint(1, 0, 3, 0);
  assert.ok(mesh.positions.some((v, i) => i % 3 === 0 && v === endPoint[0] && mesh.positions[i + 1] === endPoint[1] && mesh.positions[i + 2] === endPoint[2]));
  assert.ok(cutaway.colors.includes('#efb469'), 'the deck is highlighted in cutaway');
});

test('registry credits the desk builder or adding author, validates module statistics and skips bad geometry', () => {
  const email = '363262555+loopfunder-desk[bot]@users.noreply.github.com';
  const { index, skipped } = registry.buildModulesIndex([
    { file: 'm001.json', text: rawModule('m001'), email, message: 'm001 (#1)\n\nBuilder: ~signal-lab' },
    { file: 'm002.json', text: rawModule('m002'), email: '42+alice@users.noreply.github.com', name: 'alice', message: 'Builder: ~mallory' },
    { file: 'm003.json', text: '{"id":"m003","title":"Incomplete"}' },
  ]);
  assert.deepEqual(skipped.map((item) => item.file), ['m003.json']);
  assert.deepEqual(index.modules.map((entry) => [entry.id, entry.title, entry.author, entry.routeCells]), [
    ['m001', 'Arrival Concourse', '~signal-lab', 12],
    ['m002', 'Tidal Garden', 'alice', 14],
  ]);
  const output = view.registryEntries(index);
  assert.deepEqual(output.map((entry) => view.authorLine(entry.author)), ['By signal-lab (desk builder)', 'By @alice']);
  assert.equal(view.authorLine(null), 'Author unavailable');
});

test('the registry handles only fixed local module paths and valid author handles', () => {
  const entry = { id: 'm002', file: 'modules/m002.json', author: '<img>', title: 'Test', shapes: 1, solidCells: 12, floorCells: 12, routeCells: 12 };
  const candidates = [
    { ...entry, file: '../../outside.json' },
    { ...entry, file: 'https://example.org/m002.json' },
    { ...entry, file: 'modules/m001.json' },
    { ...entry, id: 'm061', file: 'modules/m061.json' },
    { ...entry, routeCells: '12' },
    entry,
    { ...entry, author: 'spurious' },
  ];
  assert.deepEqual(view.registryEntries({ modules: candidates }), [{ ...entry, author: null }]);
});

test('page resources and vendored renderer resolve from a subpath with a matching CSP hash', () => {
  const html = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
  const map = /<script type="importmap">([\s\S]*?)<\/script>/.exec(html)[1];
  const hash = createHash('sha256').update(map, 'utf8').digest('base64');
  assert.ok(html.includes(`'sha256-${hash}'`));
  const absolute = [...html.matchAll(/(?:src|href)="((?:\/|[a-z]+:)[^"]*)"/gi)].map((match) => match[1]);
  assert.deepEqual(absolute, ['https://loopfunder.com/help-build/ring-station']);
  assert.match(html, /aria-describedby="scene-description"/);
  assert.match(html, /<nav[^>]+aria-label="Built modules"/);
  for (const target of Object.values(JSON.parse(map).imports)) assert.ok(target.startsWith('./'), target);
  const main = readFileSync(new URL('../src/main.js', import.meta.url), 'utf8');
  assert.ok(!/innerHTML|insertAdjacentHTML|outerHTML|https?:\/\//.test(main));
});

test('a lookalike App or malformed Builder trailer cannot claim desk credit', () => {
  const desk = '363262555+loopfunder-desk[bot]@users.noreply.github.com';
  for (const email of ['loopfunder-desk[bot]@users.noreply.github.com', '12+loopfunder-desk-evil[bot]@users.noreply.github.com', desk + '.example']) {
    assert.equal(registry.authorFrom({ email, message: 'Builder: ~bob' }), null);
  }
  for (const message of ['Builder: bob', 'Builder: ~bob extra', ' Builder: ~bob', 'Builder: ~-bob', 'Builder: ~<script>']) {
    assert.equal(registry.authorFrom({ email: desk, message }), null);
  }
  const out = `${desk}\0loopfunder-desk[bot]\0m004 (#12)\n\nBuilder: ~bob\n\x1e\n99+alice@users.noreply.github.com\0Alice\0m004 first\n\x1e\n`;
  assert.deepEqual(registry.parseLog(out), { email: desk, name: 'loopfunder-desk[bot]', message: 'm004 (#12)\n\nBuilder: ~bob\n' });
});

test('long single-word titles and handles wrap in the description and detail credit', () => {
  const css = readFileSync(new URL('../src/style.css', import.meta.url), 'utf8');
  for (const selector of ['.description', '.detail > p']) {
    const rules = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)];
    assert.ok(rules.some(([, selectors, body]) =>
      selectors.split(',').map(s => s.trim()).includes(selector) && /overflow-wrap:\s*anywhere/.test(body)), selector);
  }
});

test('desk builder credit uses the configured numeric App identity', () => {
  const project = JSON.parse(readFileSync(new URL('../desk/project.json', import.meta.url)));
  const credit = id => registry.authorFrom({ email: id + '+loopfunder-desk[bot]@users.noreply.github.com', message: 'Builder: ~crew' });
  assert.equal(credit(project.desk_bot_id), '~crew');
  assert.equal(credit(project.desk_bot_id+1), null);
});

test('the viewer handles both mobile graphics context transitions', () => {
  const scene = readFileSync(new URL('../src/scene.js', import.meta.url), 'utf8');
  for (const [event, lost] of [['lost', true], ['restored', false]]) {
    const handler = scene.match(new RegExp("addEventListener\\('webglcontext" + event + "'([\\s\\S]*?)\\n  \\}\\);"));
    assert.ok(handler, event);
    assert.ok(handler[1].includes('lost = ' + lost));
    assert.ok(handler[1].includes('onGraphicsChange(' + !lost + ')'));
  }
});
