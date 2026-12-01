import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { Box3, Vector3 } from '../vendor/three/three.module.js';
import { meshModule, stationPoint } from '../src/geometry.js';

const load = (name) => import('../src/' + name + '.js').catch(error => {
  if (error.code === 'ERR_MODULE_NOT_FOUND' && error.url?.endsWith('/' + name + '.js')) return {};
  throw error;
});
const data = JSON.parse(readFileSync(new URL('../modules/m060.json', import.meta.url)));

test('the detailed dock keeps every published hull triangle aligned to its berth', async () => {
  const art = await load('dock-model');
  assert.equal(typeof art.createDockModel, 'function', 'dock model required');
  const model = art.createDockModel(data);
  const hull = model.getObjectByName('Accepted hull');
  const raw = meshModule(data);
  model.updateMatrixWorld(true);
  const positions = hull.geometry.getAttribute('position');
  assert.equal(positions.count, raw.positions.length / 3);
  for (let i = 0; i < positions.count; i++) {
    const world = hull.localToWorld(new Vector3().fromBufferAttribute(positions, i));
    assert.ok(world.distanceTo(new Vector3().fromArray(raw.positions, i * 3)) < .0001);
  }
  const gantries = model.getObjectByName('Crane rails');
  assert.equal(gantries.children.length, data.shapes.filter(s => s.material === 'ice').length);
  const box = new Box3().setFromObject(model);
  assert.ok(box.getSize(new Vector3()).length() < 38, 'hardware stays berth-sized');
  assert.ok(box.max.y > 8, 'crane superstructure rises above the authored hull');
});

test('cutaway exposes the original walking surface without overhead inspection hardware', async () => {
  const art = await load('dock-model');
  assert.equal(typeof art.createDockModel, 'function', 'dock cutaway required');
  const cut = art.createDockModel(data, {cutaway: true});
  assert.equal(cut.getObjectByName('Crane rails'), undefined);
  const hull = cut.getObjectByName('Accepted hull');
  assert.equal(hull.geometry.getAttribute('position').count, meshModule(data, {cutaway:true}).colors.length);
});

test('the exterior, crane rail and cargo deck have distinct usable frames in a narrow or wide viewport', async () => {
  const art = await load('dock-views');
  assert.equal(typeof art.dockView, 'function', 'inspection frames required');
  const frames = ['exterior','gantries','deck'].map(id => art.dockView(id, 1.8));
  assert.equal(new Set(frames.map(v => v.target.join(','))).size, 3);
  for (const [i,id] of ['exterior','gantries','deck'].entries()) {
    const mobile = art.dockView(id, .8);
    assert.ok(mobile.halfHeight > frames[i].halfHeight);
    assert.ok(frames[i].halfHeight > 0 && frames[i].halfHeight < 14);
    assert.ok(frames[i].eye.every(Number.isFinite));
  }
  assert.deepEqual(art.dockView('unknown',1), art.dockView('exterior',1));
  assert.deepEqual(stationPoint(60,6,3.5,0).length, 3);
});

test('the survey resolves published credit and metrics from the registry, including unavailable credit', async () => {
  const survey = await load('dock-record');
  assert.equal(typeof survey.dockRecord, 'function', 'validated survey record required');
  const row = {id:'m060',title:data.title,file:'modules/m060.json',shapes:14,solidCells:85,floorCells:36,routeCells:16,author:'~fixture-crew'};
  assert.deepEqual(survey.dockRecord({modules:[row]},data), {entry:row, credit:'By fixture-crew (desk builder)'});
  assert.equal(survey.dockRecord({modules:[{...row,author:null}]},data).credit,'Author unavailable');
  assert.equal(survey.dockRecord({modules:[]},data),null);
  assert.equal(survey.dockRecord({modules:[row]},{...data,id:'m001'}),null);
});

test('the standalone survey offers named camera stops, a focusable viewport and the public atlas route', () => {
  let html='';
  try {html=readFileSync(new URL('../src/dock-survey.html',import.meta.url),'utf8');} catch {}
  for(const id of ['exterior','gantries','deck']) assert.ok(html.includes('data-view="'+id+'"'),id);
  assert.match(html,/<canvas[^>]*tabindex="0"/);
  assert.match(html,/href="\.\.\/#m060"/);
});

test('the cargo dock has a separate bridge and detachable cooling banks in the exterior only', async () => {
  const {createDockModel} = await load('dock-model');
  const full=createDockModel(data), cut=createDockModel(data,{cutaway:true});
  for(const name of ['Control cabin','Thermal bank']) {
    assert.ok(full.getObjectByName(name)?.children.length,name);
    assert.equal(cut.getObjectByName(name),undefined);
  }
});
