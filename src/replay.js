import { handle, project, readDesk } from './activity.js';
import { registryHandle } from './geometry.js';
import { isModuleId } from './station.js';

export function makeReplay(built, history) {
  const steps = [], current = new Set(), former = new Set();
  for (const r of history?.items ?? []) {
    if (!isModuleId(r?.item_id) || !Number.isFinite(Date.parse(r.accepted_at))) continue;
    const removed = Number.isFinite(Date.parse(r.removed_at));
    const installed = removed ? null : built.get(r.item_id);
    const builder = registryHandle(installed?.entry.author) || handle(r.handle);
    const step = {id:r.item_id, title:r.title, handle:builder, date:r.accepted_at, historical:removed};
    steps.push(step);
    if (removed) {
      former.add(step.id);
      steps.push({...step, date:r.removed_at, removal:step});
    } else current.add(step.id);
  }
  for (const [id, {entry}] of built) {
    if (!current.has(id)) steps.push({id, title:entry.title, handle:registryHandle(entry.author)});
  }
  const order = s => s.date ? Date.parse(s.date) : former.has(s.id) ? Infinity : -Infinity;
  steps.sort((a,b) => order(a)-order(b) || a.id.localeCompare(b.id));
  return {
    length:steps.length, duration:Math.min(40000,250*steps.length),
    frame(position) {
      const active = new Map();
      for (const s of steps.slice(0,position)) {
        if (!s.removal) active.set(s.id,s);
        else if (active.get(s.id) === s.removal) active.delete(s.id);
      }
      const end = position === steps.length;
      const models = end ? built : new Map([...built].filter(([id]) => active.has(id) && !active.get(id).historical));
      const outlines = end ? new Map() : new Map([...active].filter(([id]) => !models.has(id)));
      return {models, outlines, step:steps[position-1], count:models.size+outlines.size, end};
    }
  };
}

export function replayControls({station, draw, mode, reduced}) {
  const el = id => document.getElementById(id);
  let active = false, generation = 0, historyRead, plan, position, elapsed, stamp, raf, playing;
  const play = el('play'), scrub = el('scrubber');
  function pause() {
    playing = false;
    cancelAnimationFrame(raf);
    play.textContent = plan && position === plan.length ? 'Play again' : 'Play';
  }
  function show(next, animate = false) {
    position = next;
    const frame = plan.frame(next), s = frame.step;
    const date = s?.date ? new Date(s.date).toISOString().slice(0,10)+' UTC' : next ? 'Date unrecorded' : 'Before the first placement';
    const label = s ? s.id.toUpperCase()+' · '+(s.removal ? 'Removed' : s.handle ? 'Placed by '+s.handle : 'Placed') : 'Empty ring';
    const report = [date,frame.count+' installed',label].join(' · ');
    el('replay-event').textContent = report;
    scrub.value = String(next);
    scrub.setAttribute('aria-valuetext', report);
    draw(frame, animate && !reduced.matches);
  }
  function tick(now) {
    if (!playing) return;
    elapsed += (now-stamp)*Number(el('speed').value);
    stamp = now;
    const next = Math.min(plan.length,Math.floor(elapsed*plan.length/plan.duration));
    if (next !== position) show(next,true);
    if (next === plan.length) pause();
    else raf = requestAnimationFrame(tick);
  }
  function start() {
    if (!plan?.length) return;
    if (position === plan.length) show(0);
    elapsed = plan.duration*position/plan.length;
    stamp = performance.now();
    playing = true;
    play.textContent = 'Pause';
    raf = requestAnimationFrame(tick);
  }
  async function set(enabled, focus) {
    if (active === enabled) return;
    active = enabled;
    const epoch = ++generation;
    pause();
    plan = null;
    el('replay-panel').hidden = !active;
    el('replay').hidden = active;
    el('live-panel').hidden = active;
    mode(active);
    if (focus) el(active ? 'back-live' : 'replay').focus();
    if (!active) { draw(null); return; }
    el('replay-panel').dataset.ready = 'false';
    el('replay-event').textContent = 'Opening history…';
    scrub.disabled = play.disabled = true;
    draw({models:new Map(),outlines:new Map()});
    historyRead ??= readDesk('timeline',null,fetch,AbortSignal.timeout(7000)).then(r =>
      r.project === project && Array.isArray(r.items) ? r : null).catch(() => null);
    const data = await historyRead;
    if (generation !== epoch) return;
    plan = makeReplay(station.built,data);
    el('history-note').textContent = data?.truncated ? 'Partial history' : data ? '' : 'Published modules · history unavailable';
    scrub.max = String(plan.length);
    scrub.disabled = play.disabled = !plan.length;
    show(0);
    el('replay-panel').dataset.ready = 'true';
    if (!reduced.matches && !document.hidden) start();
  }
  function navigate(enabled) {
    const url = new URL(location.href);
    if (enabled) url.searchParams.set('replay','1');
    else url.searchParams.delete('replay');
    history.pushState(null,'',url);
    void set(enabled,true);
  }
  el('replay').onclick = e => {
    if (e.ctrlKey || e.shiftKey || e.altKey || e.metaKey) return;
    e.preventDefault(); navigate(true);
  };
  el('back-live').onclick = () => navigate(false);
  play.onclick = () => playing ? pause() : start();
  scrub.oninput = () => { if (plan) {show(Number(scrub.value)); pause();} };
  const sync = () => set(new URLSearchParams(location.search).get('replay') === '1',false);
  window.addEventListener('popstate',sync);
  document.addEventListener('visibilitychange',() => {if (document.hidden) pause();});
  reduced.addEventListener('change',() => {if (reduced.matches) pause();});
  return {sync,get active(){return active;}};
}
