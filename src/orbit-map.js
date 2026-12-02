import { stationPoint } from './geometry.js';
import { BERTHS, moduleId } from './station.js';
import { statusLabel } from './activity.js';

const ns = 'http://www.w3.org/2000/svg';
const svg = tag => document.createElementNS(ns,tag);
export function focusPoint(id) {
  if (!id) return {x:0,y:0};
  const [x,,y] = stationPoint(Number(id.slice(1)),6,3.5,0);
  return {x,y,slot:id};
}

// The paths share the renderer's camera and station coordinates. In drawing
// mode the same paths project onto the deck plan without a graphics context.
export function orbitMap(root, caption, inspect, look) {
  const sites = [], people = svg('g');
  let visitors = [], visible = true, replaying = false;
  const fallback = ([x,y,z]) => [240+x*1.1,140+z*.69-y];
  let project = fallback, highlighted;
  for (let n = 1; n <= BERTHS; n++) {
    const id = moduleId(n), group = svg('g'), outline = svg('path'), marker = svg('path'), hint = svg('title');
    const corners = [[.35,-2],[11.65,-2],[11.65,9],[.35,9]].map(([s,r]) => stationPoint(n,s,r,0));
    const mast = [[6,3,1],[6,3,12],[8,3,9],[6,3,8]].map(([s,r,y]) => stationPoint(n,s,r,y));
    let label = '';
    group.dataset.berth = id;
    group.append(hint,outline,marker);
    outline.classList.add('footprint'); marker.classList.add('mast');
    root.append(group);
    function hover() {
      if (!group.hasAttribute('tabindex')) return;
      highlighted = id;
      caption.textContent = label;
      look(id);
    }
    function clear() {
      if (highlighted === id) {highlighted = null; caption.textContent = '';}
    }
    group.addEventListener('pointerleave',() => {if (document.activeElement !== group) clear();});
    group.addEventListener('blur',clear);
    group.addEventListener('pointerenter',hover);
    group.addEventListener('focus',hover);
    group.addEventListener('click',() => { if (!replaying && group.hasAttribute('tabindex')) inspect(id); });
    group.addEventListener('keydown',e => {
      if ((e.key === 'Enter' || e.key === ' ') && group.hasAttribute('tabindex')) {
        e.preventDefault(); inspect(id);
      }
    });
    sites.push({id,group,outline,marker,corners,mast,describe(text) {
      if (highlighted === id) caption.textContent = text;
      label = text; hint.textContent = text; group.setAttribute('aria-label',text);
    }});
  }
  root.append(people);
  function path(points) {
    return 'M'+points.map(p => project(p).map(v => v.toFixed(2)).join(',')).join('L')+'Z';
  }
  function position(projection) {
    if (!visible) return;
    project = projection ?? fallback;
    for (const site of sites) {
      site.outline.setAttribute('d',path(site.corners));
      if (site.group.dataset.state === 'claimed') site.marker.setAttribute('d',path(site.mast));
      else if (['checked','submitted','agreeing'].includes(site.group.dataset.state)) {
        const [x,y] = project(site.mast[0]);
        site.marker.setAttribute('d','M'+(x-2)+','+(y-5)+'l2,2 4,-5');
      }
    }
    visitors.forEach((p,i) => {
      const [x,y] = project([p.x,5,p.y]);
      people.children[i].setAttribute('transform','translate('+x+' '+y+')');
    });
  }
  function peers(rows) {
    visitors = rows;
    people.replaceChildren(...rows.map(p => {
      const dot = svg('circle'), title = svg('title');
      dot.setAttribute('r','2.5');dot.setAttribute('class','visitor');title.textContent = p.label;dot.append(title);
      return dot;
    }));
    position(project);
  }
  function sync(station, models, frame, detail, selected, arrival) {
    visible = !detail;
    root.toggleAttribute('hidden',!visible);
    replaying = Boolean(frame);
    for (const site of sites) {
      const {id,group} = site, entry = models.get(id)?.entry;
      const slot = station.briefs.get(id), historical = frame?.outlines.get(id);
      const status = frame ? null : station.status(id);
      const state = entry ? 'built' : historical ? 'historical' : status?.state ?? (!frame && station.isOpen(id) ? 'open' : 'vacant');
      group.dataset.state = state;
      group.classList.toggle('arriving',Boolean(entry && arrival(id)));
      group.classList.toggle('selected',id === selected);
      const text = statusLabel(status) || (entry ? 'Installed' : historical ? 'Historical outline' : state === 'open' ? 'Open berth' : 'Unassigned');
      site.describe([id.toUpperCase(),entry?.title ?? slot?.title ?? historical?.title,text].filter(Boolean).join(' · '));
      if (!frame && (entry || slot && (station.isOpen(id) || status))) {
        group.setAttribute('tabindex','0'); group.setAttribute('role','button');
      } else { group.removeAttribute('tabindex');group.removeAttribute('role'); }
    }
    position(project);
  }
  return {sync,position,peers};
}
