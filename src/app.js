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

const viewer = createRingViewer({
  container: stageEl,
  plateLayer,
  onSelect: (id) => renderInspector(id),
  onFlyChange: (active) => {
    if (!flyBtn) return;
    flyBtn.classList.toggle('is-active', active);
    flyBtn.textContent = active ? 'Stop fly-along' : 'Fly along ring';
  },
});

// The sector the page opens on: a docked module when there is one, else the m060 showcase berth.
function heroBerthId() {
  const items = indexData?.items ?? [];
  if (items.some((i) => i.id === 'm060' && i.built)) return 'm060';
  return items.find((i) => i.built)?.id ?? 'm060';
}

function selectBerth(id, frame = true) {
  renderInspector(id);
  if (frame) viewer.focusBerth(id);
  window.history.replaceState(null, '', `#${id}`);
}

function renderInspector(id) {
  if (!indexData) return;
  const item = indexData.items.find((it) => it.id === id);
  if (!item) return;
  inspectorEl.replaceChildren();

  const head = el('div', 'insp-head');
  head.append(el('span', 'insp-id', `${item.id.toUpperCase()} · SECTOR ${item.sector_angle_deg}°`), el('span', `badge badge-${item.tier}`, item.tier));
  inspectorEl.appendChild(head);
  inspectorEl.appendChild(el('h3', 'insp-title', item.part?.title ?? item.title));

  if (item.preview) {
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
  focusBtn.addEventListener('click', () => viewer.focusBerth(item.id));
  actions.appendChild(focusBtn);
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
  const apply = (step) => {
    const frame = replayFrame(replayData, step);
    viewer.setVisibleIds(frame.ids);
    replayCaptionEl.textContent = frame.event
      ? `${step} / ${replayData.events.length} · ${frame.event.id.toUpperCase()} ${frame.event.title}`
      : `0 / ${replayData.events.length} · Empty orbital ring`;
  };
  apply(replayData.events.length);
  replayRangeEl.addEventListener('input', () => { replayPlaying = false; clearInterval(replayTimer); replayPlayBtn.textContent = 'Play build'; apply(Number(replayRangeEl.value)); });
  replayPlayBtn.addEventListener('click', () => {
    if (replayPlaying) { replayPlaying = false; clearInterval(replayTimer); replayPlayBtn.textContent = 'Play build'; return; }
    replayPlaying = true; replayPlayBtn.textContent = 'Pause';
    let cur = 0; replayRangeEl.value = '0'; apply(0);
    replayTimer = setInterval(() => {
      cur += 1;
      if (cur > replayData.events.length) { replayPlaying = false; clearInterval(replayTimer); replayPlayBtn.textContent = 'Play build'; return; }
      replayRangeEl.value = String(cur); apply(cur);
    }, 900);
  });
}

filterEl.addEventListener('change', renderList);
skyBtn.addEventListener('click', () => { skyBtn.textContent = viewer.toggleSky() ? 'Orbital lighting' : 'Studio lighting'; });
flyBtn?.addEventListener('click', () => { viewer.toggleFly(); });
overviewBtn.addEventListener('click', () => viewer.focusOverview());
m060Btn.addEventListener('click', () => selectBerth(heroBerthId(), true));

const res = await fetch('./parts/index.json');
indexData = await res.json();
statsEl.textContent = `${indexData.counts.built} docked · ${indexData.counts.open} open of the first ${indexData.counts.total} berths · ${BERTH_COUNT} berths on the ring`;
renderList();
renderCredits();
await viewer.loadModules(indexData.items);
setupReplay();

const hashId = location.hash.replace(/^#/, '');
const initialId = indexData.items.some((i) => i.id === hashId) ? hashId : heroBerthId();
selectBerth(initialId, true);

const activity = watchActivity({
  onUpdate(st) { liveMap = st.live; viewer.setLiveConstruction(liveMap); renderList(); },
  onOffline() {},
});
activity.setLive(true);
