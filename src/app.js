import { createRingViewer } from './viewer3d.js';
import { claimUrl, slotLabel, watchActivity } from './activity.js';
import { makeReplay, replayFrame } from './replay.js';
import { BERTH_COUNT } from './ring-grid.js';

const stageEl = document.getElementById('stage');
const plateLayer = document.getElementById('plate-layer');
const inspectorEl = document.getElementById('inspector');
const listEl = document.getElementById('berth-list');
const creditsEl = document.getElementById('credits-list');
const statsEl = document.getElementById('station-stats');
const filterEl = document.getElementById('tier-filter');
const skyBtn = document.getElementById('sky-toggle');
const flyBtn = document.getElementById('fly-ring');
const overviewBtn = document.getElementById('view-overview');
const m060Btn = document.getElementById('view-m060');
const replayBarEl = document.getElementById('replay-bar');
const replayRangeEl = document.getElementById('replay-range');
const replayPlayBtn = document.getElementById('replay-play');
const replayCaptionEl = document.getElementById('replay-caption');

let indexData = null;
let liveMap = new Map();
let replayData = null;
let replayPlaying = false;
let replayTimer = null;

function el(tag, className, text) {
  const n = document.createElement(tag);
  if (className) n.className = className;
  if (text !== undefined) n.textContent = text;
  return n;
}

function contributorHref(handle) {
  const h = String(handle || '').trim();
  if (h.startsWith('@') && h.length > 1) return `https://github.com/${encodeURIComponent(h.slice(1))}`;
  if (h) return `https://loopfunder.com/help-build/ring-station/by/${encodeURIComponent(h)}`;
  return 'https://loopfunder.com/help-build/ring-station';
}

function makeLink(href, text, className = '', external = true) {
  const a = document.createElement('a');
  if (className) a.className = className;
  a.href = href;
  a.textContent = text;
  if (external) { a.target = '_blank'; a.rel = 'noopener noreferrer'; }
  return a;
}

let viewer = null;
let selectedId = null;
let finishReplay = () => {};
let still = null;
try {
  viewer = createRingViewer({
    container: stageEl,
    plateLayer,
    onSelect: (id) => selectBerth(id, false),
    onFlyChange(active) {
      flyBtn.classList.toggle('is-active', active);
      flyBtn.setAttribute('aria-pressed', String(active));
      flyBtn.textContent = active ? 'Stop flight' : 'Fly along ring';
    },
  });
} catch (error) {
  // A device without WebGL can still browse the same models and credits.
  console.warn('3D unavailable. Showing studio renders.', error.message);
  still = el('img', 'stage-still');
  stageEl.replaceChildren(still, el('p', 'stage-caption', 'Still preview · 3D requires WebGL'));
  stageEl.closest('.stage-card').classList.add('is-still');
}

// The sector the page opens on: a docked module when there is one, else the m060 showcase berth.
function heroBerthId() {
  const items = indexData?.items ?? [];
  if (items.some((i) => i.id === 'm060' && i.built)) return 'm060';
  return items.find((i) => i.built)?.id ?? 'm060';
}

function selectBerth(id, reveal = true, updateUrl = true) {
  if (!indexData?.items.some((item) => item.id === id)) return;
  selectedId = id;
  finishReplay();
  renderInspector(id);
  viewer?.focusBerth(id);
  for (const card of listEl.children) {
    card.setAttribute('aria-pressed', String(card.dataset.berthId === id));
  }
  if (updateUrl) window.history.replaceState(null, '', `#${id}`);
  if (reveal) {
    stageEl.closest('.stage-card').scrollIntoView({ block: 'start' });
    stageEl.querySelector('canvas')?.focus({ preventScroll: true });
  }
}

function renderInspector(id) {
  if (!indexData) return;
  const item = indexData.items.find((it) => it.id === id);
  if (!item) return;
  inspectorEl.replaceChildren();
  if (still) {
    still.src = item.preview;
    still.alt = item.part?.title ?? item.title;
  }

  const head = el('div', 'insp-head');
  head.append(el('span', 'insp-id', `${item.id.toUpperCase()} · SECTOR ${item.sector_angle_deg}°`), el('span', `badge badge-${item.tier}`, item.tier));
  inspectorEl.appendChild(head);
  inspectorEl.appendChild(el('h3', 'insp-title', item.part?.title ?? item.title));

  if (item.preview && !still) {
    const img = document.createElement('img');
    img.className = 'insp-preview';
    img.src = item.preview;
    img.alt = `${item.part?.title ?? item.title} studio render`;
    inspectorEl.appendChild(img);
  }
  inspectorEl.appendChild(el('p', 'insp-summary', item.part?.note ?? item.detail.summary));

  const meta = el('dl', 'insp-meta');
  const addRow = (k, v) => meta.append(el('dt', '', k), el('dd', '', v));
  addRow('Berth envelope', '24 × 14 × 12 m · Flanges at X = ±12 m');
  addRow('Effort', `${item.detail.effort.label} (~${item.detail.effort.minutes} min)`);
  if (item.built && item.geometry) {
    const maker = item.builder || '~ring-seed';
    const makerDd = el('dd', '');
    makerDd.appendChild(makeLink(contributorHref(maker), maker, 'credit-link'));
    meta.append(el('dt', '', 'Maker'), makerDd);
    addRow('Geometry', `${item.geometry.triangles.toLocaleString()} tris · ${item.geometry.materials} PBR mats`);
    addRow('Off-axis surface', `${(item.geometry.off_axis_area_share * 100).toFixed(1)}% · ${item.geometry.distinct_normals} normals`);
    addRow('Bundle', `${(item.part.total_bytes / 1024).toFixed(1)} KB (${item.part.licence})`);
  } else {
    const liveRow = liveMap.get(item.id);
    if (liveRow) addRow('Desk status', slotLabel(liveRow));
  }
  inspectorEl.appendChild(meta);

  const actions = el('div', 'insp-actions');
  const focusBtn = el('button', 'btn', 'Frame berth');
  focusBtn.type = 'button';
  focusBtn.addEventListener('click', () => selectBerth(item.id));
  if (viewer) actions.appendChild(focusBtn);
  if (item.built && item.part.gltfUrl) {
    const model = makeLink(item.part.gltfUrl, 'Download glTF', 'btn', false);
    model.download = item.id + '.gltf';
    actions.appendChild(model);
  }
  if (!item.built) {
    const claim = makeLink(claimUrl(item.id), 'Claim berth ticket', 'btn btn-primary');
    actions.appendChild(claim);
  }
  inspectorEl.appendChild(actions);

  const ul = el('ul', 'insp-needs');
  for (const n of item.detail.needs) ul.appendChild(el('li', '', n));
  inspectorEl.append(el('h4', 'insp-sub', 'Ticket requirements'), ul);
}

function renderList() {
  if (!indexData) return;
  const f = filterEl.value;
  listEl.replaceChildren();
  for (const item of indexData.items) {
    if (f === 'built' && !item.built) continue;
    if (f === 'open' && item.built) continue;
    if (['starter', 'standard', 'showcase'].includes(f) && item.tier !== f) continue;
    const card = el('button', `berth-card ${item.built ? 'is-built' : 'is-open'}`);
    card.type = 'button';
    card.dataset.berthId = item.id;
    card.setAttribute('aria-pressed', String(item.id === selectedId));
    const img = document.createElement('img');
    img.src = item.preview;
    img.alt = '';
    img.loading = 'lazy';
    img.decoding = 'async';
    card.appendChild(img);
    card.appendChild(el('strong', 'card-title', `${item.id.toUpperCase()} · ${item.part?.title ?? item.title}`));
    card.appendChild(el('span', 'card-sub', item.built
      ? `${item.builder} · ${item.geometry.triangles.toLocaleString()} tris`
      : `${item.tier} · ${item.detail.effort.label}`));
    card.addEventListener('click', () => selectBerth(item.id, true));
    listEl.appendChild(card);
  }
}

function renderCredits() {
  creditsEl.replaceChildren();
  for (const entry of indexData.credits ?? []) {
    const li = el('li', 'credit-row');
    const strong = el('strong', '');
    strong.appendChild(makeLink(contributorHref(entry.handle), entry.handle, 'credit-link'));
    li.append(strong, el('span', '', ' — '));
    (entry.modules ?? []).forEach((m, idx) => {
      if (idx > 0) li.appendChild(el('span', '', ', '));
      const a = makeLink(`#${encodeURIComponent(m.id)}`, `${m.id.toUpperCase()} ${m.title}`, 'credit-piece-link', false);
      a.addEventListener('click', (e) => { e.preventDefault(); selectBerth(m.id, true); });
      li.appendChild(a);
    });
    creditsEl.appendChild(li);
  }
}

function setupReplay() {
  replayData = makeReplay(indexData.items);
  if (!replayData.events.length) return;
  replayBarEl.hidden = false;
  replayRangeEl.max = String(replayData.events.length);
  replayRangeEl.value = String(replayData.events.length);
  const total = replayData.events.length;
  const apply = (step) => {
    const frame = replayFrame(replayData, step);
    viewer.setVisibleIds(frame.ids);
    replayRangeEl.value = String(step);
    const caption = frame.end
      ? `${total} modules docked`
      : frame.event
        ? `${step} / ${total} · ${frame.event.id.toUpperCase()} ${frame.event.title}`
        : `0 / ${total} · Empty orbital ring`;
    replayCaptionEl.textContent = caption;
    replayRangeEl.setAttribute('aria-valuetext', caption);
  };
  const stop = () => {
    replayPlaying = false;
    clearInterval(replayTimer);
    replayPlayBtn.textContent = 'Play build';
  };
  finishReplay = () => {
    stop();
    apply(total);
  };
  apply(total);
  replayRangeEl.addEventListener('input', () => {
    stop();
    viewer.focusOverview();
    apply(Number(replayRangeEl.value));
  });
  replayPlayBtn.addEventListener('click', () => {
    if (replayPlaying) { stop(); return; }
    viewer.focusOverview();
    replayPlaying = true;
    replayPlayBtn.textContent = 'Pause';
    let step = Number(replayRangeEl.value);
    if (step === total) step = 0;
    apply(step);
    replayTimer = setInterval(() => {
      apply(++step);
      if (step === total) stop();
    }, 900);
  });
}

filterEl.addEventListener('change', renderList);
skyBtn.addEventListener('click', () => { skyBtn.textContent = viewer.toggleSky() ? 'Orbital lighting' : 'Studio lighting'; });
flyBtn?.addEventListener('click', () => { viewer.toggleFly(); });
overviewBtn.addEventListener('click', () => viewer.focusOverview());
m060Btn.addEventListener('click', () => selectBerth(selectedId ?? heroBerthId(), true));
document.getElementById('zoom-in').addEventListener('click', () => viewer?.zoom(.82));
document.getElementById('zoom-out').addEventListener('click', () => viewer?.zoom(1 / .82));

const res = await fetch('./parts/index.json');
indexData = await res.json();
statsEl.textContent = `${indexData.counts.built} docked · ${indexData.counts.open} open of the first ${indexData.counts.total} berths · ${BERTH_COUNT} berths on the ring`;
renderList();
renderCredits();
const loading = viewer?.loadModules(indexData.items);
if (viewer) setupReplay();

const hashId = location.hash.slice(1);
const direct = indexData.items.some((i) => i.id === hashId);
selectBerth(direct ? hashId : heroBerthId(), direct, false);
window.addEventListener('hashchange', () => selectBerth(location.hash.slice(1), true, false));
await loading;

const activity = watchActivity({
  onUpdate(st) {
    liveMap = st.live;
    viewer?.setLiveConstruction(liveMap);
    if (selectedId && indexData.items.some((item) => item.id === selectedId && !item.built)) {
      renderInspector(selectedId);
    }
  },
  onOffline() {},
});
activity.setLive(true);
