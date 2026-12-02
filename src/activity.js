import { isModuleId } from './station.js';
import { isRenderableModule, registryEntries } from './geometry.js';

const endpoint = 'https://loopfunder.com/api/desk';
export const project = 'ring-station';
export const interval = 15000;
const states = new Set(['claimed', 'submitted', 'checked', 'agreeing']);
export const handle = value => typeof value === 'string' && /^[~@]?[a-z0-9](?:[a-z0-9]|-(?=[a-z0-9])){0,38}$/i.test(value) ? value : '';
export function statusLabel(row) {
  if (!row) return '';
  if (row.state === 'accepted') return 'Accepted · awaiting published module';
  const builder = handle(row.handle);
  return row.state === 'claimed' ? (builder ? 'Claimed by ' + builder : 'Claimed') :
    'Being checked' + (builder ? ' · ' + builder : '');
}

export async function readDesk(action, cursor, get = fetch, signal) {
  const query = new URLSearchParams({action, project});
  if (cursor) query.set('since', cursor);
  const response = await get(endpoint + '?' + query, {credentials:'omit', cache:'no-cache', signal});
  if (!response.ok) throw Error('Desk unavailable');
  return response.json();
}

export class Station {
  published = new Map();
  built = new Map();
  briefs = new Map();
  live = new Map();
  accepted = new Map();
  removed = new Map();
  observed = new Map();
  arrivals = new Map();
  seq = -1;
  initialized = false;
  missing = 0;

  activity(page) {
    if (typeof page?.cursor !== 'string' || !Array.isArray(page.live) || !Array.isArray(page.events))
      throw Error('Incomplete activity');
    const firstRead = this.seq < 0;
    this.cursor = page.cursor;
    this.live = new Map(page.live.filter(r => isModuleId(r?.item_id) && states.has(r.state)).map(r => [r.item_id,r]));
    for (const e of page.events) {
      if (!isModuleId(e?.item_id) || !Number.isSafeInteger(e.seq) || e.seq <= this.seq) continue;
      this.seq = e.seq;
      if (e.kind === 'removed') {
        this.removed.set(e.item_id, this.published.get(e.item_id)?.signature);
        this.accepted.delete(e.item_id);
        this.observed.delete(e.item_id);
      }
      if (e.kind === 'accepted') {
        this.accepted.set(e.item_id,e);
        // A bootstrap feed includes past installations and withdrawals. The
        // last transition is the one that applies to the current publication.
        if (firstRead || this.removed.has(e.item_id) && !this.published.has(e.item_id)) this.removed.delete(e.item_id);
      }
    }
    this.reconcile();
  }

  publish({models, slots, briefs = [], missing, listed = models}, now = Date.now()) {
    for (const slot of [...briefs,...slots]) this.briefs.set(slot.id, slot);
    this.open = new Set(slots.map(slot => slot.id));
    for (const id of this.published.keys()) {
      if (!models.has(id)) {
        this.observed.delete(id);
        if (this.open.has(id) && !this.removed.has(id)) this.accepted.delete(id);
      }
    }
    for (const [id, signature] of this.removed) {
      if (!listed.has(id)) this.removed.delete(id);
      else if (models.has(id) && this.accepted.has(id) && models.get(id).signature !== signature) this.removed.delete(id);
    }
    for (const [id,item] of models) {
      if (this.initialized && this.published.get(id)?.signature !== item.signature) {
        this.observed.set(id,new Date(now).toISOString());
        this.arrivals.set(id,now);
      }
    }
    this.published = models;
    this.initialized = true;
    this.missing = missing;
    this.reconcile();
  }

  reconcile() {
    this.built = new Map([...this.published].filter(([id]) => !this.removed.has(id)));
  }
  isOpen(id) {
    return this.open?.has(id) || this.removed.has(id) && this.briefs.has(id);
  }
  status(id) {
    if (this.built.has(id)) return null;
    return this.live.get(id) ?? (this.accepted.has(id) ? {state:'accepted'} : null);
  }
}

export async function readPublished(get, signal, previous = new Map()) {
  async function json(path) {
    const r = await get(path, {cache:'no-cache', credentials:'omit', signal});
    if (!r.ok) throw Error('Module data unavailable');
    return r.json();
  }
  const index = await json('./modules/index.json');
  if (!Array.isArray(index?.modules)) throw Error('Invalid manifest');
  const validBrief = s => isModuleId(s?.id) && typeof s.title === 'string' &&
    Array.isArray(s.needs);
  const slots = (index.open ?? []).filter(validBrief);
  const briefs = (index.briefs ?? []).filter(validBrief);
  const showcase = new Set(index.modules.filter(r => r.tier === 'showcase').map(r => r.id));
  const entries = registryEntries(index).sort((a,b) => Number(showcase.has(b.id))-Number(showcase.has(a.id)));
  let missing = 0;
  const rows = await Promise.all(entries.map(async entry => {
    try {
      const data = await json(entry.file);
      if (isRenderableModule(data,entry.id)) {
        const signature = JSON.stringify([entry,data]);
        const old = previous.get(entry.id);
        return [entry.id,old?.signature === signature ? old : {entry,data,signature}];
      }
    } catch {}
    missing++;
    const old = previous.get(entry.id);
    if (old && JSON.stringify(old.entry) === JSON.stringify(entry)) return [entry.id,old];
  }));
  return {slots, briefs, missing, listed:new Set(entries.map(e => e.id)), models:new Map(rows.filter(Boolean))};
}

// Each source keeps its own clock. A stalled desk never delays a local arrival.
export function watcher(read, apply, failed, {schedule=setTimeout, cancel=clearTimeout, backoff=false} = {}) {
  let active = false, timer, controller, delay = interval;
  async function poll() {
    const request = controller = new AbortController();
    try {
      const data = await read(AbortSignal.any([request.signal, AbortSignal.timeout(9000)]));
      if (request.signal.aborted) return;
      apply(data);
      delay = interval;
    } catch {
      if (request.signal.aborted) return;
      failed();
      if (backoff) delay = Math.min(240000,delay * 2);
    } finally {
      if (active && controller === request) timer = schedule(poll,delay);
    }
  }
  return enabled => {
    if (active === enabled) return;
    active = enabled;
    if (enabled) { delay = interval; void poll(); }
    else { cancel(timer); controller?.abort(); }
  };
}

export function relative(at, now = Date.now()) {
  const minutes = Math.max(0, Math.floor((now-Date.parse(at))/60000));
  if (!Number.isFinite(minutes)) return 'Date unrecorded';
  if (!minutes) return 'Just now';
  if (minutes < 60) return minutes+'m ago';
  if (minutes < 1440) return Math.floor(minutes/60)+'h ago';
  return Math.floor(minutes/1440)+'d ago';
}

// One honest count. Founding modules are the ones in the repository that were
// never desk tickets; contributors' modules, open berths and the ticket total
// come only from the desk's public board, read when the page loads.
export function deskTally(board) {
  const items = Array.isArray(board?.items) ? board.items.filter(r => isModuleId(r?.item_id)) : null;
  const open = board?.counters?.open, merged = board?.counters?.merged;
  if (!items?.length || !Number.isSafeInteger(open) || !Number.isSafeInteger(merged)) return null;
  return {
    tickets:new Set(items.map(r => r.item_id)),
    merged:new Set(items.filter(r => r.state === 'merged').map(r => r.item_id)),
    mergedCount:merged, open, total:items.length,
  };
}

export function stationCount(ids, ticketIds, tally, accepted = new Set()) {
  const tickets = new Set([...ticketIds, ...(tally?.tickets ?? [])]);
  const founding = [...ids].filter(id => !tickets.has(id));
  const contributed = tally ? null : [...ids].filter(id => tickets.has(id));
  const contributors = tally ? tally.mergedCount : contributed.length;
  // A berth shows built only when it is a founding module or the desk says merged.
  const shown = new Set([...ids].filter(id => !tickets.has(id) || !tally || tally.merged.has(id) || accepted.has(id)));
  const built = founding.length + contributors;
  const modules = n => n + (n === 1 ? ' module' : ' modules');
  let text = modules(built) + ' built: ' + founding.length + ' founding, ' + contributors + ' by contributors';
  if (tally) text += ' · ' + tally.open + ' open of ' + tally.total + (tally.total === 1 ? ' berth' : ' berths') + ' on the desk';
  return {built, founding:founding.length, contributors, shown, text};
}
