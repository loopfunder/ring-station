import { BERTHS, MATERIALS, moduleId } from './station.js';
import { authorLine, registryHandle, stationPoint } from './geometry.js';
import { Station, deskTally, handle, readDesk, readPublished, relative, stationCount, statusLabel, watcher } from './activity.js';
import { replayControls } from './replay.js';
import { presence } from './presence.js';
import { orbitMap, focusPoint } from './orbit-map.js';

import { openBerths, describeModule } from './catalogue.js';
import { deckRoute } from './deck-route.js';
import { drawModule } from './drawing.js';

const byId = (id) => document.getElementById(id);
const station = new Station();
let models = station.built, frame = null;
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
let tally = null;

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
  function tile(n,s,r,w,d,h,color) {
    ctx.fillStyle = color;
    ctx.beginPath();
    for (const [i,[slice,lane]] of [[s,r],[s+w,r],[s+w,r+d],[s,r+d]].entries()) {
      const [x,y,z] = stationPoint(n,slice,lane,h);
      ctx[i ? 'lineTo' : 'moveTo'](240+x*1.1,140+z*.69-y);
    }
    ctx.fill();
  }
  for (const [id,{data}] of models) {
    const n = Number(id.slice(1));
    data.floor.forEach((row,s) => [...row].forEach((cell,r) => {
      if (cell === '#') tile(n,s,r,1,1,0,'#d2c5a4');
    }));
    for (const {at:[s,r,y],size:[w,d,h],material} of data.shapes)
      tile(n,s,r,w,d,y+h,MATERIALS[material]);
  }
}

// Lit 3D renders come from tools/make-renders.mjs. A module installed after
// the last render run keeps its hull and deck plan until the next run.
function renderedThumb(img, id, fallback) {
  img.addEventListener('error', function retry() {
    img.removeEventListener('error', retry);
    fallback();
  });
  img.src = './thumbs/render/' + id + '.webp';
}

function createRow({ entry }) {
  const link = document.createElement('a');
  link.href = '#' + entry.id;
  const thumb = document.createElement('img');
  thumb.className = 'thumb';
  renderedThumb(thumb, entry.id, () => { thumb.src = './thumbs/' + entry.id + '.svg'; });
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
  byId('berths').replaceChildren();
  const count = stationCount(entries.map(entry => entry.id), station.briefs.keys(), player.active ? null : tally, new Set(station.accepted.keys()));
  for (let i = 1; i <= BERTHS; i++) {
    const tick = document.createElement('i');
    if (count.shown.has(moduleId(i))) tick.className = 'built';
    byId('berths').append(tick);
  }
  const line = registryFailed ? 'Module manifest unavailable' : player.active ? count.shown.size + ' installed in this replay frame' : count.text;
  if (byId('built-line').textContent !== line) byId('built-line').textContent = line;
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
  const id = player.active ? '' : hash || first;
  const slot = !player.active && !models.has(id) && (station.isOpen(id) || station.status(id)) && station.briefs.get(id);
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
  const invalid = hash && !['atlas', 'station'].includes(hash) && !item && !slot && !player.active;
  title.textContent = item ? item.entry.title : slot ? slot.title : player.active ? 'Station replay' : registryFailed ? 'Manifest unavailable' :
    invalid ? 'Berth unavailable' : total ? 'Whole station' : 'Waiting for the first module';
  document.title = item && hash === selected ? item.entry.title + ' · Ring Station' : 'Ring Station · Loopfunder Help build';
  byId('berth-label').textContent = selected ? 'Berth ' + selected.toUpperCase() + ' / 6° sector' : 'Station overview';
  byId('detail').hidden = !item;
  byId('manual-link').hidden = true;
  byId('copy').textContent = 'Copy link';
  byId('copy-status').textContent = '';
  overview.hidden = !first || player.active;
  overview.href = item || slot ? '#station' : '#' + first;
  overview.textContent = item || slot ? 'Whole ring ↗' : 'Inspect module ↗';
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
  byId('rotate').hidden = Boolean(item) || motion.matches || player.active;
  byId('rotate').textContent = rotating ? 'Pause rotation' : 'Resume rotation';
  byId('cutaway').hidden = !item;
  byId('cutaway').setAttribute('aria-pressed', String(cutaway));
  byId('controls').hidden = walking || !first || (!item && graphics !== 'ready');
  byId('world').hidden = walking || graphics !== 'ready';
  byId('plan').hidden = walking || graphics === 'ready' || registryFailed;
  if (!byId('plan').hidden) {
    byId('plan').classList.toggle('ring-plan',!item);
    if (item) drawModule(byId('plan'), item.data, { cutaway, angle, zoom });
    else drawRing(byId('plan'));
    byId('plan').setAttribute('aria-label', item ? (cutaway ? 'Cutaway drawing of ' : 'Hull drawing of ') + item.entry.title : total + ' occupied berths around the ring');
  }
  byId('view-mode').textContent = walking ? 'Deck plan · flange to flange' : graphics === 'ready' ? (cutaway ? 'Cutaway · walkable deck' : '3D view · drag to turn') :
    registryFailed ? 'No geometry available' : item ? (cutaway ? 'Cutaway drawing' : 'Axonometric drawing') : 'Berth map';
  byId('graphics-status').hidden = walking || graphics !== 'unavailable' || !first;
  byId('graphics-status').textContent = 'Showing a technical drawing because WebGL is unavailable on this device.';
  map.sync(station,models,frame,Boolean(item),slot?.id,id => (station.arrivals.get(id) ?? 0) > Date.now()-1800 && !player.active || id === animatedStep);
  if (graphics !== 'ready') map.position(null);
  byId('map-caption').hidden = Boolean(item) || player.active;

  const card = byId('slot-card');
  card.hidden = !slot;
  if (slot) renderCards(card,[slot]);
  scene?.setModules(models,id => player.active ? (animatedStep === id ? Date.now() : null) : station.arrivals.get(id));
  scene?.show(selected ?? null, cutaway, rotating && !player.active, (picked) => { if (!player.active) location.hash = picked; });
}

function focusInspector() {
  byId('atlas').scrollIntoView({ block: 'start' });
  title.focus({ preventScroll: true });
}
window.addEventListener('hashchange', () => {
  const id = location.hash.slice(1);
  visitors.move(focusPoint(station.built.has(id) || station.briefs.has(id) ? id : null));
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


let animatedStep = null;
const visitors = presence((peers,count) => {
  map.peers(peers);
  byId('people-count').textContent = count === null ? '' : count + (count === 1 ? ' person here' : ' people here');
});
const map = orbitMap(byId('orbit-map'),byId('map-caption'),id => {
  if (location.hash === '#'+id) focusInspector();
  else location.hash = id;
},id => { stopRotation(); visitors.move(focusPoint(id)); });
const board = document.querySelector('.contribute').href;
const cardKeys = new WeakMap();
function renderCards(list,slots) {
  const status = id => statusLabel(station.status(id));
  const key = JSON.stringify(slots.map(slot => [slot,status(slot.id)]));
  if (cardKeys.get(list) === key) return;
  cardKeys.set(list,key);
  openBerths(list,slots,board,status);
}

let priorStates = new Map(), stripKey, deskOnline = false;
function happening() {
  const lines = [], arrivals = [];
  function row(id,title,label,at) {return {id,title,label,at};}
  for (const [id,live] of station.live) {
    if (!models.has(id)) lines.push(row(id,station.briefs.get(id)?.title || id,statusLabel(live),live.since));
  }
  for (const id of new Set([...models.keys(),...station.accepted.keys()])) {
    const item = models.get(id), event = station.accepted.get(id);
    if (!item && station.live.has(id)) continue;
    const builder = registryHandle(item?.entry.author) || handle(event?.handle);
    arrivals.push(row(id,item?.entry.title || station.briefs.get(id)?.title || id,
      item ? builder ? 'Placed by '+builder : 'Placed · builder unrecorded' : statusLabel({state:'accepted'}),
      event?.at || station.observed.get(id)));
  }
  arrivals.sort((a,b) => (Date.parse(b.at)||0)-(Date.parse(a.at)||0));
  lines.push(...arrivals.slice(0,5));
  const current = new Map(lines.map(line => [line.id,line.label]));
  const changes = lines.filter(line => priorStates.get(line.id) !== line.label).map(line => line.title+' · '+line.label);
  for (const [id] of priorStates) {
    if (deskOnline && !current.has(id) && station.isOpen(id) && !station.status(id)) changes.push(id.toUpperCase()+' · Open berth');
  }
  priorStates = current;
  if (changes.length) byId('activity-status').textContent = changes.join('. ');
  const rendered = lines.map(l => [l.id,l.title,l.label,relative(l.at)]);
  const key = JSON.stringify(rendered);
  if (key === stripKey) return;
  stripKey = key;
  const list = byId('activity-list');
  const focused = document.activeElement?.closest?.('#activity-list a')?.hash;
  list.replaceChildren(...rendered.map(([id,title,label,time]) => {
    const li = document.createElement('li'), a = document.createElement('a');
    a.href = '#'+id; a.textContent = title;
    li.append(a,span('activity-meta',label+' · '+time)); return li;
  }));
  if (!rendered.length) list.textContent = 'No current activity.';
  if (focused) [...list.querySelectorAll('a')].find(a => a.hash === focused)?.focus({preventScroll:true});
}

let manifestKey, peopleWanted = !motion.matches;
function syncPresence() {
  const show = ready && peopleWanted && !document.hidden && !player.active;
  visitors.enable(show);
  byId('people').setAttribute('aria-pressed',String(peopleWanted));
  byId('people').textContent = peopleWanted ? 'Hide visitors' : 'Show visitors';
  byId('people-tools').hidden = player.active;
}
byId('people').onclick = () => { peopleWanted = !peopleWanted; syncPresence(); };
motion.addEventListener('change',e => { if (e.matches) peopleWanted = false; syncPresence(); update(); });

function render() {
  if (!ready) return;
  models = frame?.models ?? station.built;
  total = models.size + (frame?.outlines.size ?? 0);
  missing = station.missing;
  const key = JSON.stringify([...models.values()].map(i => i.entry));
  if (key !== manifestKey) {
    manifestKey = key;
    byId('modules').replaceChildren(); links.clear();
    for (const item of models.values()) createRow(item);
  }
  occupancy([...models.values()].map(i => i.entry));
  const slots = [...station.briefs.values()].filter(s => station.isOpen(s.id) && !models.has(s.id) && !station.status(s.id));
  byId('open-list').hidden = player.active || !slots.length;
  if (!player.active) {
    renderCards(byId('slot-grid'),slots);
    byId('open-count').textContent = slots.length+' available';
    happening();
  }
  const progress = byId('progress');
  const status = registryFailed ? 'Manifest unavailable' : total+(total === 1 ? ' module' : ' modules')+(player.active ? ' in replay' : ' loaded');
  if (progress.textContent !== status) progress.textContent = status;
  progress.dataset.ready = String(!registryFailed && !missing);
  document.querySelector('nav[aria-label="Built modules"]').setAttribute('aria-busy','false');
  const empty = byId('empty');
  empty.hidden = !registryFailed && !missing && total > 0;
  empty.textContent = registryFailed ? 'The module manifest could not load.' : missing ? 'Some module files are unavailable.' :
    player.active ? 'The ring is empty.' : 'The ring is waiting for its first module.';
  const first = models.values().next().value;
  if (first && (inspect.dataset.module !== first.entry.id || inspect.href.endsWith('#atlas') && !player.active)) {
    inspect.dataset.module = first.entry.id;
    inspect.href = '#'+first.entry.id;
    const deck = document.createElement('img');
    deck.className='inspect-deck'; deck.alt=''; deck.width=160; deck.height=86;
    const { data } = first;
    renderedThumb(deck,first.entry.id,() => {
      const plan = document.createElement('canvas');
      plan.width=144; plan.height=84; plan.className='inspect-deck'; plan.setAttribute('aria-hidden','true');
      drawDeck(plan,data,true);
      deck.replaceWith(plan);
    });
    inspect.replaceChildren(deck,document.createTextNode('Inspect '+first.entry.title),span('inspect-arrow','↓'));
  } else if (!first) {
    inspect.dataset.module = ''; inspect.href = '#atlas'; inspect.textContent = 'View station atlas ↓';
  }
  byId('modules').inert = player.active;
  if (player.active) inspect.href = '#atlas';
  update();
}

let requestedScene = false, landedTimer;
function highlightEnd() {
  clearTimeout(landedTimer);
  landedTimer = setTimeout(() => {animatedStep = null; update();},1850);
}
function settled() {
  if (!ready) {
    ready = true;
    render();
    if (station.built.has(location.hash.slice(1)) || station.briefs.has(location.hash.slice(1))) visitors.move(focusPoint(location.hash.slice(1)));
    if (location.hash && location.hash !== '#atlas') focusInspector();
    void player.sync();
    syncPresence();
  } else render();
}
const local = watcher(signal => readPublished(fetch,signal,station.published),snapshot => {
  station.publish(snapshot);
  registryFailed = false;
  settled();
  if ([...station.arrivals.values()].some(at => at > Date.now()-1800)) highlightEnd();
  if (requestedScene) return;
  requestedScene = true;
  import('./scene.js').then(({startScene}) => {
    scene = startScene(byId('world'),models,{onInteract:stopRotation,onProject:map.position,reduced:motion,onGraphicsChange(available) {
      graphics = available ? 'ready' : 'unavailable'; update();
    }});
    graphics = 'ready'; update();
  }).catch(() => {graphics = 'unavailable'; update();});
},() => {registryFailed = !station.initialized; settled();});
// The board is read once at page load. If it fails, the count line keeps only
// the built and founding part and never shows a stale open or ticket total.
readDesk('board',null,fetch,AbortSignal.timeout(9000)).then(board => {tally = deskTally(board); render();},() => {});
const desk = watcher(signal => readDesk('activity',station.cursor,fetch,signal),page => {
  station.activity(page); deskOnline = true; render();
},() => {station.live.clear(); deskOnline = false; render();}, {backoff:true});

const player = replayControls({station, reduced:motion, mode(active) {
  byId('map-caption').textContent = '';
  syncSources();
}, draw(next,animate) {
  frame = next;
  animatedStep = animate && !next.step?.removal ? next.step?.id : null;
  if (animatedStep) highlightEnd();
  render();
}});
function syncSources() {
  const enabled = !document.hidden && !player.active;
  local(enabled); desk(enabled); syncPresence();
}
document.addEventListener('visibilitychange',syncSources);
window.addEventListener('pagehide',() => {local(false); desk(false); visitors.enable(false); clearTimeout(landedTimer);});
window.addEventListener('pageshow',syncSources);
syncSources();
