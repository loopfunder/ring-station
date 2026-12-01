import { BERTHS } from './station.js';
import { authorLine, isRenderableModule, registryEntries } from './geometry.js';

const byId = (id) => document.getElementById(id);
const list = byId('modules');
const progress = byId('progress');
const description = byId('scene-description');
const detail = byId('detail');
const graphicsStatus = byId('graphics-status');
const rotate = byId('rotate');
const cutaway = byId('cutaway');
const overview = byId('overview');
const cameraControls = ['rotate', 'cutaway', 'left', 'right', 'closer', 'farther'].map(byId);
const modelFiles = new Map();
const rows = new Map();
const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
let scene = null;
let selected = null;
let rotating = !motion.matches;
let showingCutaway = false;
let registryUnavailable = false;
let missingFiles = 0;

async function loadJson(path) {
  const response = await fetch(path, { credentials: 'same-origin', cache: 'no-cache' });
  if (!response.ok) throw new Error(`Unable to load ${path}`);
  return response.json();
}

function createRow(entry) {
  const node = document.createElement('li');
  const link = document.createElement('a');
  link.href = `#${entry.id}`;

  const id = document.createElement('span');
  id.className = 'module-id';
  id.textContent = entry.id;
  const title = document.createElement('span');
  title.className = 'module-title';
  title.textContent = entry.title;
  const credit = document.createElement('span');
  credit.className = 'module-author';
  credit.textContent = authorLine(entry.author);
  title.append(credit);
  const arrow = document.createElement('span');
  arrow.className = 'module-arrow';
  arrow.textContent = '↗';
  arrow.setAttribute('aria-hidden', 'true');
  link.append(id, title, arrow);
  node.append(link);
  list.append(node);
  rows.set(entry.id, link);
}

function update() {
  const hash = location.hash.slice(1);
  const entry = modelFiles.get(hash)?.entry;
  const next = entry?.id ?? null;
  if (next !== selected) showingCutaway = false;
  selected = next;
  for (const [id, link] of rows) {
    if (id === selected) link.setAttribute('aria-current', 'true');
    else link.removeAttribute('aria-current');
  }

  const count = modelFiles.size;
  byId('scene-title').textContent = entry ? entry.title : 'Station overview';
  progress.textContent = registryUnavailable ? 'Module manifest unavailable' :
    entry ? `Berth ${entry.id.toUpperCase()} · 6° sector` : `${count} / ${BERTHS} berths built`;
  description.textContent = entry ?
    `${entry.title}, ${authorLine(entry.author).toLowerCase()}. Its two flanges are joined by a ${entry.routeCells}-cell corridor. ${showingCutaway ? 'Cutaway highlights the walkable deck.' : 'Cutaway reveals the deck when 3D graphics are available.'}` :
    `The ring has 60 evenly spaced berths. Fine lines mark vacant positions. Select a built module to examine it.${hash ? ' That berth is unavailable.' : ''}`;
  overview.hidden = !hash;
  rotate.hidden = Boolean(entry);
  rotate.textContent = rotating ? 'Pause rotation' : 'Resume rotation';
  cutaway.hidden = !entry;
  cutaway.setAttribute('aria-pressed', String(showingCutaway));
  detail.hidden = !entry;
  if (entry) {
    byId('detail-title').textContent = entry.title;
    byId('detail-author').textContent = authorLine(entry.author);
    byId('stat-route').textContent = `${entry.routeCells} cells`;
    byId('stat-floor').textContent = `${entry.floorCells} cells`;
    byId('stat-solid').textContent = `${entry.solidCells} cells`;
    byId('stat-shapes').textContent = String(entry.shapes);
  }
  const empty = byId('empty');
  empty.hidden = count > 0 && missingFiles === 0 && !registryUnavailable;
  empty.textContent = registryUnavailable ? 'The module manifest could not be loaded.' :
    missingFiles ? `${missingFiles} module files could not be loaded.` : 'No modules have been added yet.';
  scene?.show(selected, showingCutaway, rotating, (id) => { location.hash = id; });
}

function stopRotation() {
  if (!rotating) return;
  rotating = false;
  rotate.textContent = 'Resume rotation';
  scene?.setRotation(false);
}

window.addEventListener('hashchange', update);
motion.addEventListener('change', (event) => { if (event.matches) stopRotation(); });
rotate.addEventListener('click', () => { rotating = !rotating; update(); });
cutaway.addEventListener('click', () => { showingCutaway = !showingCutaway; update(); });
byId('left').addEventListener('click', () => { stopRotation(); scene?.turn(-1); });
byId('right').addEventListener('click', () => { stopRotation(); scene?.turn(1); });
byId('closer').addEventListener('click', () => { stopRotation(); scene?.zoom(0.8); });
byId('farther').addEventListener('click', () => { stopRotation(); scene?.zoom(1.25); });

async function init() {
  try {
    const entries = registryEntries(await loadJson('modules/index.json'));
    const loaded = await Promise.all(entries.map(async (entry) => {
      try {
        const data = await loadJson(entry.file);
        if (isRenderableModule(data, entry.id)) return { entry, data };
      } catch {
        // Keep valid modules inspectable when one file is unavailable.
      }
      return null;
    }));
    for (const item of loaded) {
      if (!item) { missingFiles++; continue; }
      modelFiles.set(item.entry.id, item);
      createRow(item.entry);
    }
  } catch {
    registryUnavailable = true;
  }
  update();

  try {
    const { startScene } = await import('./scene.js');
    scene = startScene(byId('world'), modelFiles, { onInteract: stopRotation, onGraphicsChange: setGraphicsAvailable });
    update();
  } catch {
    setGraphicsAvailable(false);
  }
}

function setGraphicsAvailable(available) {
  graphicsStatus.hidden = available;
  graphicsStatus.textContent = '3D graphics are unavailable here. Open a module in the manifest to read its details.';
  for (const control of cameraControls) control.disabled = !available;
  byId('world').classList.toggle('unavailable', !available);
}

init();
