import { BERTHS, moduleId } from './station.js';
import { authorLine, isRenderableModule, registryEntries } from './geometry.js';

import { openBerths, describeModule } from './catalogue.js';
import { deckRoute } from './deck-route.js';
import { drawModule } from './drawing.js';

const byId = (id) => document.getElementById(id);
const models = new Map();
const links = new Map();
const motion = matchMedia('(prefers-reduced-motion: reduce)');
const palette = matchMedia('(prefers-color-scheme: dark)');
const title = byId('scene-title');
const inspect = byId('inspect');
const overview = byId('overview');
let selected = null;
let walking = false;
let route = [];
let step = 0;
let scene;
let ready = false;
let graphics = 'loading';
let rotating = !motion.matches;
let cutaway = false;
let angle = -.94;
let zoom = 1;
let registryFailed = false;
let missing = 0;
let total = 0;

function setTheme(theme) {
  if (theme) document.documentElement.dataset.theme = theme;
  const dark = theme ? theme === 'dark' : palette.matches;
  const label = dark ? 'Switch to light theme' : 'Switch to dark theme';
  byId('theme').setAttribute('aria-label', label);
  byId('theme').title = label;
}
let savedTheme;
try { savedTheme = localStorage.getItem('ring-station-theme'); } catch {}
setTheme(['light', 'dark'].includes(savedTheme) ? savedTheme : null);
byId('theme').hidden = false;
byId('theme').addEventListener('click', () => {
  const dark = document.documentElement.dataset.theme
    ? document.documentElement.dataset.theme === 'dark' : palette.matches;
  const next = dark ? 'light' : 'dark';
  setTheme(next);
  try { localStorage.setItem('ring-station-theme', next); } catch {}
});
palette.addEventListener('change', () => setTheme(document.documentElement.dataset.theme));

async function loadJson(path) {
  const response = await fetch(path, { credentials: 'same-origin', cache: 'no-cache' });
  if (!response.ok) throw new Error('Module data unavailable');
  return response.json();
}

function span(className, text) {
  const element = document.createElement('span');
  element.className = className;
  element.textContent = text;
  return element;
}

function drawDeck(canvas, data, dark = false) {
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const width = canvas.width / data.floor.length;
  const height = canvas.height / data.floor[0].length;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  for (const [slice, row] of data.floor.entries()) {
    for (let lane = 0; lane < row.length; lane++) {
      const deck = row[lane] === '#';
      ctx.fillStyle = deck ? (dark ? '#e9c987' : '#476149') : (dark ? '#4e6051' : '#cad2bd');
      ctx.fillRect(slice * width + 1, lane * height + 1, width - 2, height - 2);
    }
  }
}

function drawLocator() {
  const canvas = byId('locator');
  canvas.setAttribute('aria-label', selected ? 'Station plan with berth ' + selected.toUpperCase() + ' selected' : 'Station berth plan');
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const mid = canvas.width / 2;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.strokeStyle = '#738579';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(mid, 5); ctx.lineTo(mid, 251);
  ctx.moveTo(5, mid); ctx.lineTo(251, mid);
  ctx.stroke();
  for (let i = 0; i < BERTHS; i++) {
    const id = moduleId(i + 1);
    const start = i * Math.PI / 30 - Math.PI / 2;
    ctx.lineWidth = id === selected ? 30 : 19;
    ctx.strokeStyle = id === selected ? '#ffc678' : models.has(id) ? '#caf0ca' : '#678577';
    ctx.beginPath();
    ctx.arc(mid, mid, 92, start + .012, start + Math.PI / 30 - .012);
    ctx.stroke();
  }
  ctx.fillStyle = '#fff3d6';
  ctx.font = 'bold 32px monospace';
  ctx.textAlign = 'center';
  ctx.fillRect(mid - 47, mid - 22, 94, 44);
  ctx.fillStyle = '#243c34';
  ctx.fillText(selected?.toUpperCase() || 'RING', mid, mid + 10);
}

function updateWalk(item) {
  const canvas = byId('walk-plan');
  byId('mode-bar').hidden = !item;
  byId('walk-mode').disabled = !route.length;
  byId('walk-mode').setAttribute('aria-pressed', String(walking));
  byId('hull-mode').setAttribute('aria-pressed', String(!walking));
  canvas.hidden = byId('walk-controls').hidden = !walking;
  if (!walking) return;
  const [slice, lane] = route[step];
  const status = 'Cell ' + (step + 1) + ' of ' + route.length;
  byId('walk-status').textContent = status;
  canvas.setAttribute('aria-label', status + ', slice ' + slice + ', lane ' + lane);
  byId('previous-cell').disabled = step === 0;
  byId('next-cell').disabled = step === route.length - 1;
  drawDeck(canvas, item.data, true);
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const unit = canvas.width / item.data.floor.length;
  ctx.beginPath();
  for (const [s, r] of route) ctx.lineTo((s + .5) * unit, (r + .5) * unit);
  ctx.lineWidth = 3;
  ctx.strokeStyle = '#72512e';
  ctx.stroke();
  ctx.beginPath();
  ctx.arc((slice + .5) * unit, (lane + .5) * unit, unit * .3, 0, Math.PI * 2);
  ctx.fillStyle = '#143d37';
  ctx.fill(); ctx.strokeStyle = '#fff'; ctx.stroke();
}

function drawRing(canvas) {
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.lineWidth = 14;
  for (let n = 0; n < BERTHS; n++) {
    const start = n * 2 * Math.PI / BERTHS - Math.PI / 2;
    ctx.strokeStyle = models.has(moduleId(n + 1)) ? '#e9c987' : '#617763';
    ctx.beginPath();
    ctx.ellipse(canvas.width / 2, canvas.height / 2, 158, 98, 0, start, start + Math.PI / 30 - .018);
    ctx.stroke();
  }
}

function createRow({ entry }) {
  const link = document.createElement('a');
  link.href = '#' + entry.id;
  const thumb = document.createElement('img');
  thumb.className = 'thumb';
  thumb.src = './thumbs/' + entry.id + '.svg';
  thumb.alt = '';
  thumb.width = 160;
  thumb.height = 86;
  const text = document.createElement('span');
  text.append(span('module-id', entry.id.toUpperCase()), span('module-title', entry.title),
    span('module-author', authorLine(entry.author)), span('row-stats', entry.routeCells + '-cell route · ' + entry.shapes + ' shapes'));
  const arrow = span('module-arrow', '↗');
  arrow.setAttribute('aria-hidden', 'true');
  link.append(thumb, text, arrow);
  const li = document.createElement('li');
  li.append(link);
  byId('modules').append(li);
  links.set(entry.id, link);
}

function occupancy(entries) {
  const ids = new Set(entries.map(entry => entry.id));
  for (let i = 1; i <= BERTHS; i++) {
    const tick = document.createElement('i');
    if (ids.has(moduleId(i))) tick.className = 'built';
    byId('berths').append(tick);
  }
  byId('built').textContent = registryFailed ? '—' : String(total);
  byId('percent').textContent = registryFailed ? '' : Math.round(100 * total / BERTHS) + '%';
}

function setStat(id, value, cells) {
  const node = byId(id);
  node.textContent = String(value);
  if (cells) {
    const unit = document.createElement('small');
    unit.textContent = ' cells';
    node.append(unit);
  }
}

function update() {
  if (!ready) return;
  const hash = location.hash.slice(1);
  const first = models.keys().next().value;
  const id = hash && hash !== 'atlas' ? hash : first;
  const item = models.get(id);
  if (selected !== item?.entry.id) {
    walking = false;
    step = 0;
    route = item ? deckRoute(item.data.floor) : [];
    cutaway = false;
    angle = -.94;
    zoom = 1;
  }
  selected = item?.entry.id;
  byId('detail-author').hidden = !item;
  drawLocator();
  updateWalk(item);
  for (const [key, link] of links) {
    if (key === selected) link.setAttribute('aria-current', 'true');
    else link.removeAttribute('aria-current');
  }
  const invalid = hash && !['atlas', 'station'].includes(hash) && !item;
  title.textContent = item ? item.entry.title : registryFailed ? 'Manifest unavailable' :
    invalid ? 'Berth unavailable' : total ? 'Whole station' : 'Waiting for the first module';
  document.title = item && hash === selected ? item.entry.title + ' · Ring Station' : 'Ring Station · Loopfunder Help build';
  byId('berth-label').textContent = selected ? 'Berth ' + selected.toUpperCase() + ' / 6° sector' : 'Station overview';
  byId('detail').hidden = !item;
  byId('manual-link').hidden = true;
  byId('copy').textContent = 'Copy link';
  byId('copy-status').textContent = '';
  overview.hidden = !first;
  overview.href = item ? '#station' : '#' + first;
  overview.textContent = item ? 'Whole ring ↗' : 'Inspect module ↗';
  byId('scene-description').textContent = item ?
    item.entry.title + ', ' + authorLine(item.entry.author) + '. A ' + item.entry.routeCells +
    '-cell passage joins its two ends.' + (cutaway ? ' Cutaway reveals its walkable floor.' : '') :
    'The ring has sixty berths. Built sectors contain contributed modules. Outlines mark vacant berths.';
  if (item) {
    const { entry } = item;
    const { note, palette } = describeModule(item.data, entry);
    byId('design-note').textContent = note;
    byId('materials').replaceChildren(...palette.map(([name, cells]) => span('material ' + name, name + ' · ' + cells)));
    byId('detail-author').textContent = authorLine(entry.author);
    byId('module-file').href = './' + entry.file;
    setStat('stat-route', entry.routeCells, true);
    setStat('stat-floor', entry.floorCells, true);
    setStat('stat-solid', entry.solidCells, true);
    setStat('stat-shapes', entry.shapes, false);
  }
  byId('rotate').hidden = Boolean(item);
  byId('rotate').textContent = rotating ? 'Pause rotation' : 'Resume rotation';
  byId('cutaway').hidden = !item;
  byId('cutaway').setAttribute('aria-pressed', String(cutaway));
  byId('controls').hidden = walking || !first || (!item && graphics !== 'ready');
  byId('world').hidden = walking || graphics !== 'ready';
  byId('plan').hidden = walking || graphics === 'ready' || registryFailed;
  if (!byId('plan').hidden) {
    if (item) drawModule(byId('plan'), item.data, { cutaway, angle, zoom });
    else drawRing(byId('plan'));
    byId('plan').setAttribute('aria-label', item ? (cutaway ? 'Cutaway drawing of ' : 'Hull drawing of ') + item.entry.title : total + ' occupied berths around the ring');
  }
  byId('view-mode').textContent = walking ? 'Deck plan · flange to flange' : graphics === 'ready' ? (cutaway ? 'Cutaway · walkable deck' : '3D view · drag to turn') :
    registryFailed ? 'No geometry available' : item ? (cutaway ? 'Cutaway drawing' : 'Axonometric drawing') : 'Berth map';
  byId('graphics-status').hidden = walking || graphics !== 'unavailable' || !first;
  byId('graphics-status').textContent = 'Showing a technical drawing because WebGL is unavailable on this device.';
  scene?.show(selected ?? null, cutaway, rotating, (picked) => { location.hash = picked; });
}

function focusInspector() {
  byId('atlas').scrollIntoView({ block: 'start' });
  title.focus({ preventScroll: true });
}
window.addEventListener('hashchange', () => {
  update();
  if (ready && location.hash && location.hash !== '#atlas') focusInspector();
});
document.addEventListener('click', (event) => {
  const link = event.target.closest('a');
  if (link === inspect && walking) { walking = false; update(); }
  if (link?.hash && link.hash === location.hash && models.has(link.hash.slice(1))) focusInspector();
});

function stopRotation() {
  rotating = false;
  byId('rotate').textContent = 'Resume rotation';
  scene?.setRotation(false);
}
motion.addEventListener('change', (event) => { if (event.matches) stopRotation(); });
byId('rotate').addEventListener('click', () => { rotating = !rotating; update(); });
byId('cutaway').addEventListener('click', () => { cutaway = !cutaway; update(); });
function turn(direction) {
  stopRotation();
  if (graphics === 'ready') scene.turn(direction);
  else { angle += direction * Math.PI / 12; update(); }
}
function magnify(factor) {
  stopRotation();
  if (graphics === 'ready') scene.zoom(factor);
  else { zoom = Math.max(.65, Math.min(2.5, zoom / factor)); update(); }
}
byId('walk-mode').addEventListener('click', () => { walking = true; update(); });
byId('hull-mode').addEventListener('click', () => { walking = false; update(); });
byId('previous-cell').addEventListener('click', () => { step--; updateWalk(models.get(selected)); });
byId('next-cell').addEventListener('click', () => { step++; updateWalk(models.get(selected)); });
byId('left').addEventListener('click', () => turn(-1));
byId('right').addEventListener('click', () => turn(1));
byId('closer').addEventListener('click', () => magnify(.8));
byId('farther').addEventListener('click', () => magnify(1.25));
byId('copy').addEventListener('click', async () => {
  const id = selected;
  if (!id) return;
  const url = new URL(location.href);
  url.hash = id;
  try {
    await navigator.clipboard.writeText(url.href);
    if (selected !== id) return;
    byId('copy').textContent = 'Copied';
    byId('copy-status').textContent = 'Module link copied.';
  } catch {
    if (selected !== id) return;
    const field = byId('manual-link');
    field.hidden = false;
    field.value = url.href;
    field.focus();
    field.select();
    byId('copy-status').textContent = 'The module link is selected for copying.';
  }
});

async function init() {
  let entries = [];
  try {
    const index = await loadJson('./modules/index.json');
    if (!Array.isArray(index?.modules)) throw new Error('Invalid manifest');
    entries = registryEntries(index);
    const tiers = new Map(index.modules.map(row => [row.id, row.tier]));
    entries.sort((a, b) => Number(tiers.get(b.id) === 'showcase') - Number(tiers.get(a.id) === 'showcase'));
    const slots = Array.isArray(index.open) ? index.open : [];
    openBerths(byId('slot-grid'), slots, document.querySelector('.contribute').href);
    byId('open-count').textContent = slots.length + ' available';
    byId('open-list').hidden = !slots.length;
    total = entries.length;
    const loaded = await Promise.all(entries.map(async (entry) => {
      try {
        const data = await loadJson(entry.file);
        if (isRenderableModule(data, entry.id)) return { entry, data };
      } catch {}
      return null;
    }));
    for (const item of loaded) {
      if (item) { models.set(item.entry.id, item); createRow(item); }
      else missing++;
    }
  } catch { registryFailed = true; }
  occupancy(entries);
  ready = true;
  document.querySelector('nav[aria-label="Built modules"]').setAttribute('aria-busy', 'false');
  byId('progress').textContent = registryFailed ? 'Manifest unavailable' :
    models.size + (models.size === 1 ? ' module' : ' modules') + ' loaded';
  byId('progress').dataset.ready = String(!registryFailed && !missing);
  const empty = byId('empty');
  empty.hidden = !registryFailed && !missing && total > 0;
  empty.textContent = registryFailed ? 'The module manifest could not load. Reload the page to try again.' :
    missing ? missing + (missing === 1 ? ' module file is' : ' module files are') + ' unavailable. Reload to try again.' :
    'The ring is waiting for its first module. Choose a berth on Help build to start the station.';
  const first = models.keys().next().value;
  if (first) {
    inspect.href = '#' + first;
    const { entry, data } = models.get(first);
    const deck = document.createElement('canvas');
    deck.width = 144;
    deck.height = 84;
    deck.className = 'inspect-deck';
    deck.setAttribute('aria-hidden', 'true');
    drawDeck(deck, data, true);
    const arrow = span('inspect-arrow', '↓');
    arrow.setAttribute('aria-hidden', 'true');
    inspect.replaceChildren(deck, document.createTextNode('Inspect ' + entry.title), arrow);
  } else inspect.textContent = 'View station atlas ↓';
  update();
  if (location.hash && location.hash !== '#atlas') focusInspector();
  if (!models.size) return;
  try {
    const { startScene } = await import('./scene.js');
    scene = startScene(byId('world'), models, { onInteract: stopRotation, onGraphicsChange(available) {
      graphics = available ? 'ready' : 'unavailable';
      update();
    } });
    graphics = 'ready';
  } catch { graphics = 'unavailable'; }
  update();
}

init();
