import { dockRecord } from './dock-record.js';

const views = {
  exterior: {
    label: 'Exterior', title: 'Along the terminator',
    note: 'Three lifting arms reach over the outer rail. Beneath the center hoist, a slung cargo pod hangs just clear of the inspection bridge.',
  },
  gantries: {
    label: 'Gantry heads', title: 'At the jib tip',
    note: 'Follow the open lattice from the striped counterweights to the work lights at each tip. Paired steel lines run down to the hoist blocks.',
  },
  deck: {
    label: 'Cargo deck', title: 'At suit level',
    note: 'Two suited figures stand behind the brass handrail. Above them, a row of inspection windows looks out over the suspended load.',
  },
};

const get = id => document.getElementById(id);
const canvas = get('world');
const still = get('still');
const stops = [...document.querySelectorAll('[data-view]')];
let scene, active = 'exterior', live = false;

function selectView(id) {
  active = id;
  const view = views[id];
  get('view-label').textContent = view.label;
  get('note-title').textContent = view.title;
  get('note').textContent = view.note;
  stops.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.view === id)));
  if (live) scene.inspectView(id);
  else {
    still.src = './assets/dock-' + id + '.webp';
    still.alt = view.label + ' of Terminator Crane Dock. ' + view.note;
  }
}

function setGraphics(available) {
  live = available;
  canvas.hidden = !live;
  still.hidden = live;
  get('tools').hidden = !live;
  get('caption').textContent = live ? 'Drag to orbit · Scroll or pinch to zoom' : 'Rendered plate · Choose an inspection view';
  selectView(active);
}

function drawPlan(data) {
  const chart = get('chart');
  const ctx = chart.getContext('2d');
  if (!ctx) { chart.hidden = true; return; }
  ctx.clearRect(0,0,chart.width,chart.height);
  const step = 18, left = (chart.width - data.floor.length*step)/2, top = 12;
  for (const [s,row] of data.floor.entries()) {
    for (const [r,cell] of [...row].entries()) {
      ctx.fillStyle = cell === '#' ? '#536a6a' : '#dbddd2';
      ctx.fillRect(left+s*step,top+(6-r)*step,step-2,step-2);
    }
  }
  ctx.fillStyle = '#9a4b27';
  for (const end of [left-32,left+12*step]) ctx.fillRect(end,top+3*step+7,32,2);
}

async function loadJson(url) {
  const response=await fetch(url, {credentials:'same-origin'});
  if (!response.ok) throw new Error('Module unavailable');
  return response.json();
}

async function openSurvey() {
  let data, record;
  try {
    const [index,module] = await Promise.all([loadJson('../modules/index.json'),loadJson('../modules/m060.json')]);
    data=module;
    record=dockRecord(index,data);
    if (!record) throw new Error('Missing berth');
  } catch {
    get('credit').textContent='Module record unavailable';
    get('caption').textContent='The module record could not load. Reload to try again.';
    get('chart').hidden=true;
    get('tools').hidden=true;
    stops.forEach(button=>{button.disabled=true;});
    return;
  }
  get('title').textContent=record.entry.title;
  get('credit').textContent=record.credit;
  get('metrics').textContent=record.entry.shapes+' hull shapes · '+record.entry.routeCells+'-cell passage';
  drawPlan(data);
  stops.forEach(button => button.addEventListener('click', () => selectView(button.dataset.view)));
  try {
    const {startScene} = await import('./scene.js');
    const modules=new Map([[record.entry.id,{entry:record.entry,data}]]);
    scene=startScene(canvas, modules, {studio:true, onInteract() {}, onGraphicsChange:setGraphics});
    scene.show(record.entry.id,false,false);
    setGraphics(true);
  } catch { setGraphics(false); }
}

get('minus').addEventListener('click',()=>scene?.zoom(1.2));
get('plus').addEventListener('click',()=>scene?.zoom(1/1.2));
get('reset').addEventListener('click',()=>selectView(active));
canvas.addEventListener('keydown',event=>{
  if (!scene || event.metaKey || event.ctrlKey || event.altKey) return;
  switch(event.key) {
    case 'ArrowLeft': scene.turn(-1); break;
    case 'ArrowRight': scene.turn(1); break;
    case 'ArrowUp': scene.tilt(-1); break;
    case 'ArrowDown': scene.tilt(1); break;
    case '+': case '=': scene.zoom(1/1.2); break;
    case '-': scene.zoom(1.2); break;
    case 'Home': selectView(active); break;
    default: return;
  }
  event.preventDefault();
});
openSurvey();
