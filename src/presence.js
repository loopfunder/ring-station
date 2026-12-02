import { project, handle } from './activity.js';
import { isModuleId } from './station.js';

function point(raw) {
  if (!Number.isFinite(raw?.x) || !Number.isFinite(raw.y)) return null;
  const clamp = n => Math.min(170,Math.max(-170,n));
  const result = {x:clamp(raw.x), y:clamp(raw.y)};
  if (isModuleId(raw.slot)) result.slot = raw.slot;
  return result;
}

export function presence(onChange, load = () => import('https://loopfunder.com/js/world-presence.js')) {
  let enabled = false, epoch = 0, pending = Promise.resolve(), channel, latest = {x:0,y:0}, flushTimer;
  let last = -Infinity;
  function flush() {
    if (!channel || !enabled) return;
    last = performance.now();
    try { Promise.resolve(channel.move(latest)).catch(() => {}); } catch {}
  }
  function move(raw) {
    latest = point(raw) ?? latest;
    clearTimeout(flushTimer);
    if (!channel) return;
    const wait = 200-(performance.now()-last);
    if (wait <= 0) flush(); else flushTimer = setTimeout(flush,wait);
  }
  function enable(next) {
    if (next === enabled) return pending;
    enabled = next;
    const turn = ++epoch;
    clearTimeout(flushTimer);
    const previous = channel;
    channel = null;
    let closing;
    try { closing = Promise.resolve(previous?.leave()).catch(() => {}); } catch {}
    onChange([],null);
    pending = pending.then(async () => {
      await closing;
      if (!next || turn !== epoch) return;
      try {
        const api = await load();
        if (turn !== epoch) return;
        const joined = await api.join(project,{initialPoint:latest, onChange(state) {
          if (turn !== epoch) return;
          if (!state?.enabled || !Array.isArray(state.visitors)) {onChange([],null); return;}
          const peers = [];
          for (const raw of state.visitors.slice(0,100)) {
            const p = point(raw);
            if (p && raw.key !== state.selfKey) peers.push({...p, label:handle(raw.handle) || 'a visitor'});
            if (peers.length === 50) break;
          }
          onChange(peers,Number.isSafeInteger(state.count) && state.count >= 0 ? state.count : peers.length+1);
        }});
        if (joined === false || joined?.active === false) return;
        const session = joined?.move ? joined : api;
        if (turn !== epoch) {await session.leave(); return;}
        channel = session;
        flush();
      } catch {}
    });
    return pending;
  }
  return {enable,move};
}
