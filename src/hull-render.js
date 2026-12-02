// Inspector surfaces follow the accepted boxes in station coordinates. The
// whole-ring picker and the accessible drawing use the original coarse mesh.
import * as T from '../vendor/three/three.module.js';
import { CELL_SIZE, RADIUS, stationPoint } from './geometry.js';
import { BERTHS, CENTER, LANES, SLICES } from './station.js';

const radiansPerSlice = 2 * Math.PI / (BERTHS * SLICES);
// Tint, metalness, roughness, shoulder radius (fraction of shortest side), atlas row.
const surfaces = {
  alloy:    ['#d6dedc', .66, .32, .18, 0],
  graphite: ['#4a5562', .67, .44, .15, 1],
  cobalt:   ['#517bac', .52, .32, .23, 0],
  ice:      ['#84c9ce', .64, .16, .47, null],
  amber:    ['#e2a84d', .52, .32, .25, 2],
  copper:   ['#c08060', .78, .30, .32, 2],
  jade:     ['#75af9c', .48, .34, .36, 0],
  iris:     ['#a399c2', .52, .32, .31, 0],
  collar:   ['#bbc8ca', .74, .31, .21, 1],
  deck:     ['#647987', .48, .55, .11, 3],
  route:    ['#edb76a', .32, .49, .11, 3],
};

function glazing() {
  // A continuous canopy sheet with two narrow pressure seals and a sill.
  const w = 256, h = 128, pixels = new Uint8Array(w*h*4);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const u = (x+.5)/w, v = (y+.5)/h;
    const mullion = Math.min(Math.abs(u-1/3), Math.abs(u-2/3));
    const edge = Math.min(u, 1-u, v, 1-v);
    const shade = mullion < .007 || edge < .026 ? [50,62,66]
      : mullion < .012 || edge < .04 ? [202,207,199]
      : [111+23*v, 172+17*v, 182+17*v];
    pixels.set([...shade, 255], 4*(y*w+x));
  }
  const map = new T.DataTexture(pixels,w,h);
  map.colorSpace = T.SRGBColorSpace;
  map.generateMipmaps = true;
  map.minFilter = T.LinearMipmapLinearFilter;
  map.magFilter = T.LinearFilter;
  map.needsUpdate = true;
  return map;
}

export function hullFinishes(panelAtlas = null) {
  const glass = glazing();
  return Object.fromEntries(Object.entries(surfaces).map(([name,[color, metalness, roughness]]) =>
    [name,new T.MeshStandardMaterial({ color, metalness, roughness, map: name === 'ice' ? glass : panelAtlas })]));
}

// A narrow band of samples shapes the fillet. Interior spans along the berth
// have one sample per slice so a long extrusion still follows the ring.
function axisSamples(length, radius, spans, steps) {
  const lo = -length/2, hi = length/2;
  const values = [];
  for (let i = 0; i < steps; i++) values.push(lo + radius*i/steps);
  for (let i = 0; i <= spans; i++) values.push(lo+radius + (length-2*radius)*i/spans);
  for (let i = 1; i <= steps; i++) values.push(hi-radius + radius*i/steps);
  return values;
}

function shell(berth, at, size, finish, variant) {
  const [s,r,y] = at, [length,width,height] = size;
  const centerS = s+length/2, centerR = r+width/2;
  const slice = radiansPerSlice * (RADIUS + (centerR-LANES/2)*CELL_SIZE);
  const dims = [length*slice,height*CELL_SIZE,width*CELL_SIZE];
  const radius = Math.min(Math.min(...dims)*surfaces[finish][3], .48*slice, .48*CELL_SIZE);
  const steps = finish === 'ice' || finish === 'jade' ? 4 : 2;
  const samples = dims.map((len,axis) => axisSamples(len,radius,axis === 0 ? length : 1,steps));
  const geo = new T.BoxGeometry(1,1,1,...samples.map(a => a.length-1));
  const pos = geo.getAttribute('position'), normal = geo.getAttribute('normal'), uv = geo.getAttribute('uv');
  const p = new T.Vector3(), core = new T.Vector3(), n = new T.Vector3();
  const row = surfaces[finish][4];
  for (let i = 0; i < pos.count; i++) {
    p.fromBufferAttribute(pos,i);
    // BoxGeometry gives each face its own vertices and UV orientation.
    const faceX = Math.abs(normal.getX(i)) === 1, faceY = Math.abs(normal.getY(i)) === 1;
    for (let axis = 0; axis < 3; axis++) {
      const grid = samples[axis];
      const v = grid[Math.round((p.getComponent(axis)+.5)*(grid.length-1))];
      p.setComponent(axis,v);
      core.setComponent(axis,T.MathUtils.clamp(v,-dims[axis]/2+radius,dims[axis]/2-radius));
    }
    const u = (faceX ? p.z/dims[2] : p.x/dims[0])+.5;
    const v = (faceY ? p.z/dims[2] : p.y/dims[1])+.5;
    if (row === null) uv.setXY(i,u,v);
    else uv.setXY(i,(variant%4+.008+.984*u)/4,(3-row+.008+.984*v)/4);
    n.subVectors(p,core).normalize();
    p.copy(core).addScaledVector(n,radius);
    const stationS = centerS+p.x/slice;
    const theta = ((berth-1)*SLICES+stationS)*radiansPerSlice;
    pos.setXYZ(i,...stationPoint(berth,stationS,centerR-p.z/CELL_SIZE,y+height/2+p.y/CELL_SIZE));
    normal.setXYZ(i,-Math.sin(theta)*n.x-Math.cos(theta)*n.z,n.y,Math.cos(theta)*n.x-Math.sin(theta)*n.z);
  }
  return geo;
}

export function createHull(data, finishes, { cutaway = false } = {}) {
  const group = new T.Group(), berth = Number(data.id.slice(1));
  function add(at,size,finish) {
    const height = cutaway ? Math.min(size[2],2-at[2]) : size[2];
    if (height <= 0) return;
    const geo = shell(berth,at,[size[0],size[1],height],finish,group.children.length);
    const mesh = new T.Mesh(geo,finishes[finish]);
    mesh.name = finish;
    mesh.castShadow = mesh.receiveShadow = true;
    group.add(mesh);
  }
  // A deck plate spans adjacent slices with the same footprint. Its edge
  // follows the actual route, including separate runs within one slice.
  for (let s = 0; s < SLICES;) {
    const row = data.floor[s];
    let end = s+1;
    while (end < SLICES && data.floor[end] === row) end++;
    for (const run of row.matchAll(/#+/g)) {
      add([s,run.index,-1],[end-s,run[0].length,1],cutaway ? 'route' : 'deck');
    }
    s = end;
  }
  for (const s of [0,SLICES-1]) {
    for (const r of [CENTER-1,CENTER+1]) add([s,r,-1],[1,1,3],'collar');
    add([s,CENTER-1,2],[1,3,1],'collar');
  }
  for (const shape of data.shapes) add(shape.at,shape.size,shape.material);
  return group;
}
