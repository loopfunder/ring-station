import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {Station, deskTally, readPublished, stationCount, statusLabel, watcher} from '../src/activity.js';
import {makeReplay} from '../src/replay.js';
import {presence} from '../src/presence.js';

const pages = JSON.parse(readFileSync(new URL('./fixtures/station-activity.json', import.meta.url)));
const item = id => ({entry:{id, title:id},signature:id});
const slots = [{id:'m004'}];
const pub = (...ids) => ({models:new Map(ids.map(id => [id,item(id)])),slots:ids.includes('m004')?[]:slots,missing:0});
test('replay gives installed modules their registry identity and never shows a withdrawn placement', () => {
  const built = new Map([
    ['m001', {entry:{title:'Concourse',author:'crew'}}],
    ['m002', {entry:{title:'Garden',author:'~crew'}}],
    ['m003', {entry:{title:'Array',author:'crew'}}],
  ]);
  const plan = makeReplay(built, {items:[
    {item_id:'m001',accepted_at:'2026-11-01',removed_at:'2026-11-02',handle:'~former'},
    {item_id:'m001',accepted_at:'2026-12-01',handle:'crew'}
  ]});
  const placements = Array.from({length:plan.length}, (_, i) => plan.frame(i+1).step);
  assert.deepEqual(placements.map(s=>s.handle), ['~crew', '@crew', '@crew']);
  assert.equal(placements.some(s => s.handle === '~former'), false);
});

test('activity drives berth markers, delayed publication, a withdrawal and reopening', () => {
  const s = new Station();
  s.publish(pub());
  s.activity(pages.claim);
  assert.equal(statusLabel(s.status('m004')), 'Claimed by ~pilot-builder');
  for (const state of ['submitted','checked','agreeing']) {
    s.activity({...pages.submit, live:[{...pages.submit.live[0],state}]});
    assert.equal(statusLabel(s.status('m004')), 'Being checked · ~pilot-builder');
  }
  s.activity(pages.accept);
  assert.equal(s.built.size,0);
  assert.match(statusLabel(s.status('m004')), /awaiting published/);
  s.publish(pub('m004'));
  assert.equal(s.built.size,1);
  s.activity(pages.remove);
  s.publish(pub('m004'));
  assert.equal(s.built.size,0);
  s.activity(pages.accept); // repeated old event
  assert.equal(s.built.size,0);
  s.publish(pub());
  assert.equal(s.open.has('m004'),true);
  for (const kind of ['released','rejected']) {
    s.activity(pages.claim);
    s.activity({...pages.release,events:[{...pages.release.events[0],kind}]});
    assert.equal(s.status('m004'),null);
  }
});

test('Pages retains the exact brief of a withdrawn module even on a cold visit', async () => {
  const {publicBriefs} = await import('../tools/registry/registry-format.mjs');
  const briefs = publicBriefs();
  assert.equal(briefs.length,30);
  const s = new Station();
  s.publish({...pub('m004'),briefs});
  assert.equal(s.isOpen('m004'),false);
  s.activity(pages.remove);
  assert.equal(s.built.has('m004'),false);
  assert.equal(s.isOpen('m004'),true);
  assert.equal(s.briefs.get('m004').effort.minutes,6);
  assert.deepEqual(Object.keys(s.briefs.get('m004')),['id','title','summary','tier','effort','preview','needs']);
});

test('a cancelled read cannot replace the next generation, desk backoff leaves local polling independent', async () => {
  const deferred = Promise.withResolvers();
  const calls = [], timers = [], failed = [];
  let i = 0;
  const enable = watcher(() => ++i === 1 ? deferred.promise : Promise.reject(Error('offline')),
    v => calls.push(v), () => failed.push(true),{backoff:true,schedule:(fn,ms) => timers.push({fn,ms}),cancel(){}});
  enable(true); enable(false); enable(true);
  deferred.resolve('stale');
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(calls,[]); assert.equal(failed.length,1);
  assert.equal(timers[0].ms,30000);
  await timers[0].fn(); assert.equal(timers[1].ms,60000);
  enable(false);
  const s = new Station();
  const read = path => JSON.parse(readFileSync(new URL('../'+path,import.meta.url)));
  const entry = {id:'m001',file:'modules/m001.json',title:'Arrival Concourse',shapes:8,solidCells:94,floorCells:36,routeCells:12};
  const get = async path => ({ok:true,json:() => path.endsWith('index.json') ? {modules:[entry],open:[]} : read(path)});
  s.publish(await readPublished(get));
  assert.equal(s.built.get('m001').data.id,'m001');
  const broken = path => path.endsWith('index.json') ? get(path) : Promise.reject(Error('offline'));
  const partial = await readPublished(broken,undefined,s.published);
  assert.equal(partial.missing,1); s.publish(partial);
  assert.equal(s.built.get('m001').data.id,'m001');
});

test('replay leaves removals out: a refill arrives as a normal placement and the replay ends at the published ring', () => {
  const built = pub('m001','m004').models;
  const plan = makeReplay(built,{items:[
    {item_id:'m004',accepted_at:'2026-12-03',handle:'plain'},
    {item_id:'m004',accepted_at:'2026-12-01',removed_at:'2026-12-02',handle:'~former'},
    {item_id:'m005',accepted_at:'2026-12-01',removed_at:'2026-12-02',handle:'~gone'}
  ]});
  assert.equal(plan.length,2);
  assert.equal(plan.frame(0).count,0); assert.equal(plan.frame(1).models.has('m001'),true);
  for (let i = 0; i <= plan.length; i++) {
    const f = plan.frame(i);
    assert.equal(f.outlines.size,0);
    assert.equal(f.models.has('m005'),false);
    assert.notEqual(f.step?.handle,'~former');
  }
  assert.deepEqual(plan.frame(plan.length).models,built);
  assert.equal(plan.frame(plan.length).step.handle,'plain');
  assert.equal(plan.duration,500);
});

test('count line separates founding modules from contributors and takes desk numbers from the board only', () => {
  const tickets = Array.from({length:30}, (_, i) => 'm0'+String(i+4).padStart(2,'0'));
  const merged = ['m016','m020','m027','m030'];
  const board = {counters:{open:26,merged:4}, items:tickets.map(id => ({item_id:id,state:merged.includes(id)?'merged':'open'}))};
  const tally = deskTally(board);
  const files = ['m001','m002','m003','m016','m020','m027','m030','m060'];
  const live = stationCount(files, tickets, tally);
  assert.equal(live.text,'8 modules built: 4 founding, 4 by contributors · 26 open of 30 berths on the desk');
  assert.deepEqual([...live.shown].sort(),files);
  // A module file on a ticket the board does not call merged is not shown as built.
  const stray = stationCount([...files,'m005'], tickets, tally);
  assert.equal(stray.shown.has('m005'),false);
  assert.equal(stray.built,8);
  // Desk read failed: built and founding only, never an open or ticket total.
  const offline = stationCount(files, tickets, deskTally(null));
  assert.equal(offline.text,'8 modules built: 4 founding, 4 by contributors');
  assert.doesNotMatch(offline.text,/open|desk|of 60/);
  assert.equal(deskTally({counters:{open:1},items:[]}),null);
});

test('a bootstrap feed with a withdrawn module and its refill shows only the refill as placed', () => {
  const s = new Station();
  s.publish(pub('m004'));
  s.activity({cursor:'c',live:[],events:[
    {seq:1,kind:'accepted',item_id:'m004',at:'2026-12-01T00:00:00Z',handle:'~former'},
    {seq:2,kind:'removed',item_id:'m004',at:'2026-12-01T01:00:00Z',handle:'~former'},
    {seq:3,kind:'accepted',item_id:'m004',at:'2026-12-02T00:00:00Z',handle:'~refill'},
  ]});
  assert.equal(s.built.has('m004'),true);
  assert.equal(s.accepted.get('m004').handle,'~refill');
});

test('optional presence sends clamped focus, excludes self, caps peers and ignores late callbacks', async () => {
  let callback, left = 0, last, sent;
  const p = presence((rows,count) => last = {rows,count},async () => ({
    join(project,opts) {assert.equal(project,'ring-station'); callback=opts.onChange; return {active:true,move(v){sent=v;},leave(){left++;}};}
  }));
  p.move({x:999,y:1,slot:'m004'}); await p.enable(true);
  assert.deepEqual(sent,{x:170,y:1,slot:'m004'});
  callback({enabled:true,selfKey:'self',count:61,visitors:[{key:'self',x:0,y:0},{x:NaN,y:0},
    ...Array(60).fill({key:'peer',handle:'<img>',x:12345,y:2})]});
  assert.equal(last.rows.length,50);assert.equal(last.count,61);
  assert.deepEqual(last.rows[0],{x:170,y:2,label:'a visitor'});
  await p.enable(false);callback({enabled:true,visitors:[]});assert.equal(left,1);
  assert.deepEqual(last,{rows:[],count:null});
  await presence(()=>{},async()=>{throw Error('unavailable');}).enable(true);
});
