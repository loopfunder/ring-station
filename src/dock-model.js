import * as T from '../vendor/three/three.module.js';
import { CELL_SIZE, RADIUS, meshModule, stationPoint } from './geometry.js';
import { MATERIALS } from './station.js';
import { bridge, coolingBank, stencil } from './dock-outfit.js';

let atlas;
function panelMap(ready) {
  if (typeof document === 'undefined') return null;
  if (!atlas) {
    atlas=new T.TextureLoader().load(new URL('./assets/dock-panels.webp',import.meta.url).href,ready);
    atlas.colorSpace=T.SRGBColorSpace;
    atlas.anisotropy=4;
  }
  return atlas;
}

const finishes = {
  shell: ['#d8d8c9', .49, .34], light: ['#ede6d9', .41, .42],
  steel: ['#899ba2', .75, .27], black: ['#26343e', .66, .41],
  rubber: ['#172126', .17, .87], blue: ['#476e89', .62, .39],
  brass: ['#bc7744', .72, .36], orange: ['#ed952f', .47, .37],
  red: ['#c14931', .4, .45], glass: ['#4d8289', .57, .18],
  lamp: ['#b8faff', .1, .27, '#85eafe'], work: ['#fff2b8', .1, .3, '#ffb656'],
};

function kit() {
  const materials = Object.fromEntries(Object.entries(finishes).map(([id, [color, metalness, roughness, emissive]]) =>
    [id, new T.MeshStandardMaterial({color, metalness, roughness, ...(emissive && {emissive, emissiveIntensity: 2.2})})]));
  const profile = new T.Shape();
  profile.moveTo(-.46,-.46); profile.lineTo(.46,-.46);
  profile.lineTo(.46,.46); profile.lineTo(-.46,.46); profile.closePath();
  const box = new T.ExtrudeGeometry(profile,{depth:.92,bevelEnabled:true,
    bevelSize:.04,bevelThickness:.04,bevelSegments:1,steps:1});
  box.translate(0,0,-.46);
  const shapes = {
    box, tube: new T.CylinderGeometry(1, 1, 1, 14),
    ball: new T.SphereGeometry(1, 12, 8),
  };
  return {materials, shapes};
}

// Batch repeated bolts, pipes and braces by finish and primitive per assembly.
function assembly(parent, library) {
  const batches = new Map();
  const up = new T.Vector3(0, 1, 0);
  function part(shape, finish, p, scale, q = new T.Quaternion()) {
    const key = shape + '/' + finish;
    if (!batches.has(key)) batches.set(key, {shape, finish, matrices: []});
    batches.get(key).matrices.push(new T.Matrix4().compose(new T.Vector3(...p), q, new T.Vector3(...scale)));
  }
  function link(shape, finish, a, b, w, d) {
    const start = new T.Vector3(...a);
    const end = new T.Vector3(...b);
    const axis = end.clone().sub(start);
    part(shape, finish, start.lerp(end, .5).toArray(), [w, axis.length(), d],
      new T.Quaternion().setFromUnitVectors(up, axis.normalize()));
  }
  return {
    box: (m, x, y, z, w, h, d) => part('box', m, [x,y,z], [w,h,d]),
    ball: (m, x, y, z, w, h, d) => part('ball', m, [x,y,z], [w,h,d]),
    pipe: (m,a,b,r) => link('tube',m,a,b,r,r),
    beam: (m,a,b,w,d = w) => link('box',m,a,b,w,d),
    finish() {
      for (const {shape, finish, matrices} of batches.values()) {
        const mesh = new T.InstancedMesh(library.shapes[shape], library.materials[finish], matrices.length);
        matrices.forEach((matrix,i) => mesh.setMatrixAt(i,matrix));
        mesh.castShadow = !['work','lamp'].includes(finish);
        mesh.receiveShadow = true;
        parent.add(mesh);
      }
    },
  };
}

const sliceWidth = RADIUS * Math.PI / 360;
const along = s => (6 - s) * sliceWidth;
const across = r => (r - 3.5) * CELL_SIZE;

function hullMesh(data, cutaway, inverse, ready) {
  const {positions, colors} = meshModule(data, {cutaway});
  const meshColors = new Float32Array(colors.length * 3);
  const uv = [];
  const tint = new Map([
    [MATERIALS.cobalt, '#50718a'], [MATERIALS.ice, '#c3d8d6'], [MATERIALS.amber, '#d99334'],
    [MATERIALS.graphite, '#374652'], [MATERIALS.copper, '#b27b59'], [MATERIALS.alloy, '#d9dcce'],
    ['#adc7d8', '#c6d3d2'], ['#4c7b92', '#677985'],
  ]);
  const vec = new T.Vector3(), color = new T.Color();
  for (let i = 0; i < colors.length; i++) {
    vec.fromArray(positions, i*3).applyMatrix4(inverse).toArray(positions,i*3);
    color.set(tint.get(colors[i]) ?? colors[i]).toArray(meshColors,i*3);
    if (i % 6 === 0) {
      const family = [MATERIALS.cobalt,MATERIALS.graphite].includes(colors[i]) ? 1 :
        [MATERIALS.amber,MATERIALS.copper].includes(colors[i]) ? 2 :
        ['#4c7b92','#efb469'].includes(colors[i]) ? 3 : 0;
      const col=(Math.floor(i/6)*7+Math.floor(i/30))%4;
      const left=col/4+.001, right=(col+1)/4-.001;
      const top=1-family/4-.001, bottom=1-(family+1)/4+.001;
      uv.push(left,bottom, right,bottom, right,top, left,bottom, right,top, left,top);
    }
  }
  const geo = new T.BufferGeometry();
  geo.setAttribute('position', new T.Float32BufferAttribute(positions,3));
  geo.setAttribute('color', new T.BufferAttribute(meshColors,3));
  geo.setAttribute('uv', new T.Float32BufferAttribute(uv,2));
  geo.computeVertexNormals();
  const mesh = new T.Mesh(geo, new T.MeshStandardMaterial({vertexColors:true, map: panelMap(ready), roughness:.54, metalness:.41}));
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  mesh.name = 'Accepted hull';
  return mesh;
}

function crane(p, shape, index) {
  const x = along(shape.at[0] + shape.size[0]/2);
  const z0 = across(shape.at[1]) + .35, z1 = across(shape.at[1] + shape.size[1]) + 1.2;
  const base = (shape.at[2] + shape.size[2]) * CELL_SIZE;
  const top = base + [1.80,4.8,2.8][index % 3];
  const foot = base + .35;
  const boom = t => [foot + (top - foot)*t, z0 + (z1-z0)*t];
  for (const dx of [-.32,.32]) {
    const point = (t,h) => { const [y,z] = boom(t); return [x+dx,y+h,z]; };
    p.beam('orange',point(0,0),point(1,0),.15,.22);
    p.beam('shell',point(0,.77),point(1,.77),.16,.2);
    for (let k=0; k<8; k++) {
      p.beam('brass',point(k/8, k%2 ? .74 : .04),point((k+1)/8, k%2 ? .04 : .74),.10);
      p.pipe('steel',point(k/8,.03),point(k/8,.72),.036);
    }
    p.pipe('black',[x+dx,base,z0+3.3],point(.67,0),.13);
    p.pipe('steel',[x+dx,base+.5,z0+3.2],point(.61,0),.092);
    p.beam('black',point(-.24,.3),point(0,.23),.2);
  }
  for(let k=0;k<=8;k++){
    const [y,z] = boom(k/8);
    p.pipe('steel',[x-.39,y+.72,z],[x+.39,y+.72,z],.065);
  }
  for(const side of [-1,1]){
    const offset=x+side*.75;
    for(let i=0;i<6;i++){
      const z=z0+.48+i*.95;
      p.box('black',offset,base-.57,z,.11,.62,.83);
      for(let k=0;k<4;k++) p.box('steel',offset+side*.060,base-.76+k*.13,z,.06,.044,.70);
    }
    p.pipe('brass',[offset,base-.94,z0],[offset,base-.94,z1-1.57],.060);
    p.pipe('light',[offset,base-.13,z0],[offset,base-.13,z1-1.57],.042);
  }
  p.box('black',x,base+.26,z0,.98,.53,1.15);
  p.pipe('brass',[x-.63,base+.45,z0],[x+.63,base+.45,z0],.36);
  p.box('orange',x,base+.38,z0-1.48,1.10,.72,1.38);
  for(let i=0;i<5;i++) p.box('black',x,base+.77,z0-1.97+i*.23,.98,.08,.09);
  p.box('orange',x,top+.32,z1,.94,.65,.74);
  p.pipe('black',[x-.52,top+.18,z1],[x+.52,top+.18,z1],.25);
  p.box('work',x,top+.43,z1+.385,.45,.12,.035);
  // Grooved sheave, axle cap, mounting bolts and a striped travelling block.
  for(const side of [-1,1]){
    const a=x+side*.47, b=x+side*.55;
    p.pipe('rubber',[a,top+.18,z1],[b,top+.18,z1],.295);
    p.pipe('steel',[b,top+.18,z1],[b+side*.032,top+.18,z1],.225);
    p.pipe('brass',[b+side*.032,top+.18,z1],[b+side*.070,top+.18,z1],.095);
    for(let k=0;k<6;k++){
      const a=k*Math.PI/3;
      p.ball('black',b+side*.040,top+.18+Math.sin(a)*.157,z1+Math.cos(a)*.157,.026,.037,.037);
    }
    const y=base+.45;
    p.pipe('steel',[x+side*.6,y,z0],[x+side*.7,y,z0],.30);
    p.pipe('black',[x+side*.70,y,z0],[x+side*.74,y,z0],.19);
  }
  // A cable-stayed kingpost rises over the main carriage. The two flanking
  // jibs use a lower saddle so their silhouettes separate in profile.
  const mast = base + (index === 1 ? 4.46 : 1.63);
  for(const dx of [-.34,.34]){
    p.beam('shell',[x+dx,base+.23,z0-1.53],[x+dx,mast,z0-.2],.17);
    p.beam('orange',[x+dx,base+.39,z0+.85],[x+dx,mast,z0-.2],.14);
    p.pipe('steel',[x+dx,mast,z0-.2],[x+dx,top+.8,z1-.23],.039);
    p.pipe('black',[x+dx,mast,z0-.2],[x+dx,base+.75,z0-2.03],.049);
  }
  p.pipe('brass',[x-.49,mast,z0-.2],[x+.49,mast,z0-.2],.15);
  p.ball('work',x,mast+.23,z0-.2,.075,.11,.075);
  const load = index===1 ? 2.32 : top-2.4;
  for(const dx of [-.17,.17]) p.pipe('steel',[x+dx,top+.12,z1],[x+dx,load,z1],.024);
  p.box('orange',x,load,z1,.61,.31,.42);
  for(let k=0;k<3;k++) p.beam('black',[x-.23+k*.16,load-.11,z1+.221],[x-.14+k*.16,load+.1,z1+.221],.067,.03);
  p.pipe('black',[x,load-.05,z1],[x,load-.43,z1],.08);
  if(index===1) {
    for(const dx of [-.80,.80]) p.pipe('steel',[x,load-.35,z1],[x+dx,load-1.12,z1],.027);
    p.box('brass',x,load-1.71,z1,2.18,1.18,1.17);
    for(const dx of [-.93,-.70,.70,.93]) p.box('shell',x+dx,load-1.71,z1,.10,1.27,1.24);
    for(let k=0;k<7;k++) p.box('orange',x-.51+k*.17,load-1.72,z1+.598,.06,.91,.04);
  }
}

function suit(p,x,y,z) {
  p.ball('shell',x,y+.65,z,.125,.139,.125);
  p.ball('glass',x,y+.66,z+.071,.115,.087,.069);
  p.ball('shell',x,y+.418,z,.131,.154,.103);
  p.box('orange',x,y+.45,z+.054,.208,.150,.102);
  p.box('black',x,y+.43,z+.113,.103,.065,.025);
  p.box('lamp',x-.032,y+.446,z+.13,.021,.015,.013);
  p.box('light',x,y+.43,z-.09,.20,.25,.11);
  for(const side of [-1,1]) {
    p.pipe('light',[x+side*.06,y+.33,z],[x+side*.083,y+.079,z+.027],.052);
    p.box('rubber',x+side*.08,y+.04,z+.045,.115,.08,.14);
    p.pipe('shell',[x+side*.115,y+.51,z],[x+side*.169,y+.32,z+.044],.047);
  }
}

function infrastructure(p, data) {
  // Thin coaming, tie-downs and inset tread lie on cells the contributor marked walkable.
  for(const [s,row] of data.floor.entries()) for(let r=0;r<row.length;r++) {
    if(row[r]!=='#') continue;
    const x=along(s+.5), z=across(r+.5);
    for(const dx of [-.46,.46]) p.box('black',x+dx,.018,z,.044,.035,.98);
    if(row[r+1]!=='#') p.box('orange',x,.045,z+.61,1.08,.046,.09);
    if((s+r)%2===0) p.box('work',x,-.49,z+.71,.47,.072,.055);
  }

  // Strapped pressure vessels and radiator ribs on the equipment side.
  for(const x of [-3.9,-.8,2.3]){
    p.pipe('steel',[x-1.2,-.91,-2.6],[x+1.2,-.91,-2.6],.55);
    for(const dx of [-1.20,1.20]) p.ball('steel',x+dx,-.91,-2.6,.39,.54,.54);
    for(const dx of [-.73,.73]) p.pipe('black',[x+dx-.07,-.91,-2.6],[x+dx+.07,-.91,-2.6],.60);
    p.box('black',x,.55,-3.37,2.65,1.45,1.45);
    for(let i=0;i<12;i++) p.box('blue',x-1.16+i*.21,.57,-4.13,.071,1.36,.45);
  }
  // Inspection bridge below the outer rail. The open center looks onto the route.
  p.box('black',.35,-.23,4.93,8.8,.34,1.15);
  for(let i=0;i<50;i++) p.box('steel',-3.93+i*.174,-.016,4.97,.083,.07,.88);
  for(const y of [.32,.68]) p.pipe('brass',[-4.04,y,5.47],[4.74,y,5.47],.035);
  for(let i=0;i<9;i++) p.pipe('shell',[-4.04+i*1.09,-.16,5.47],[-4.04+i*1.09,.72,5.47],.043);
  suit(p,3.44,.035,5.00);
  suit(p,2.88,.035,4.90);

  // Bolted service fascia, observation lights and low-voltage conduits.
  for(const x of [-2.7,-1.25,.20,1.65,3.1]) {
    p.box('black',x,3.57,4.99,1.37,.77,.15);
    p.box('glass',x,3.57,5.09,1.20,.55,.065);
    p.box('lamp',x,3.76,5.13,1.12,.067,.03);
    p.box('steel',x,3.57,5.14,.05,.51,.04);
    for(const dx of [-.59,.59]) p.box('shell',x+dx,3.26,5.10,.06,.06,.04);
  }
  for(const y of [3.03,2.83]) p.pipe('brass',[-3.53,y,4.99],[3.87,y,4.99],.067);
  for(let i=0;i<13;i++) p.box('black',-3.32+i*.58,2.94,4.99,.09,.41,.19);

  // Removable flange cladding and chevrons trace the actual door openings.
  for(const end of [-1,1]) {
    const x = end*7.62;
    for(const side of [-1,1]){
      const z=side*1.42;
      p.box('black',x,1.29,z,.53,2.63,1.17);
      p.box('shell',x+end*.25,1.28,z,.14,2.35,.92);
      p.box('lamp',x+end*.33,1.3,z-side*.27,.04,1.68,.095);
      for(const y of [.32,2.23]) p.box('brass',x+end*.34,y,z,.04,.10,.79);
    }
    // Segmented pressure collar. Both side posts carry the ring down to the sill;
    // the floor between them stays open for the authored passage.
    const arch=(angle,rise,face)=>[x+end*face,1.23+rise*Math.sin(angle),rise*Math.cos(angle)];
    for(let j=0;j<10;j++){
      const a=j*Math.PI/10,b=(j+1)*Math.PI/10;
      p.beam('black',arch(a,1.52,.40),arch(b,1.52,.40),.40,.34);
      p.beam(j===1||j===8?'orange':'steel',arch(a+.014,1.54,.60),arch(b-.014,1.54,.60),.17,.25);
      p.beam('light',arch(a+.026,1.74,.50),arch(b-.026,1.74,.50),.17,.17);
      const bolt=arch((a+b)/2,1.56,.70);
      p.ball('rubber',...bolt,.031,.062,.062);
    }
    for(const side of [-1,1]){
      p.box('steel',x+end*.43,.59,side*1.52,.40,1.22,.30);
      p.box('black',x+end*.64,.59,side*1.52,.09,.78,.17);
      p.box('lamp',x+end*.70,.65,side*1.52,.024,.49,.045);
    }
    p.box('blue',x,3.53,0,.53,.93,3.83);
    for(let i=0;i<6;i++) p.box(i%2?'black':'orange',x+end*.28,3.54,-.94+i*.39,.06,.20,.31);
  }

  // Handrail ladder, antenna whip and twin warning lights.
  for(const x of [3.65,4.04]) p.pipe('brass',[x,0,4.99],[x,3.03,4.99],.035);
  for(let i=0;i<13;i++) p.pipe('steel',[3.65,.14+i*.22,4.99],[4.04,.14+i*.22,4.99],.033);
  p.pipe('steel',[-3.3,4.2,-2.72],[-3.3,7.43,-2.72],.043);
  p.ball('work',-3.3,7.45,-2.72,.085,.085,.085);
}

export function createDockModel(data, {cutaway=false, onTextureReady}={}) {
  const group = new T.Group();
  const berth = Number(data.id.slice(1));
  const theta=(berth-.5)*Math.PI/30;
  group.position.fromArray(stationPoint(berth,6,3.5,0));
  group.rotation.y=Math.PI/2-theta;
  group.updateMatrix();
  group.add(hullMesh(data,cutaway,group.matrix.clone().invert(),onTextureReady));
  if(cutaway) return group;
  const library=kit();
  const rails = new T.Group();
  rails.name = 'Crane rails';
  data.shapes.filter(shape=>shape.material==='ice').forEach((shape,i)=>{
    const assemblyGroup = new T.Group();
    const parts=assembly(assemblyGroup,library);
    crane(parts,shape,i);
    parts.finish();
    rails.add(assemblyGroup);
  });
  group.add(rails);
  for(const [name, build] of [['Control cabin',bridge],['Thermal bank',(_,p)=>coolingBank(p)]]) {
    const unit=new T.Group();
    unit.name=name;
    const batch=assembly(unit,library);
    build(unit,batch,library.materials);
    batch.finish();
    group.add(unit);
  }
  stencil(group,['M 060','TERMINATOR   /   LIFT OPERATIONS'],'#d4d0b9','#1e3035',-2.58,4.87,4.95,2.47,.81);
  stencil(group,['60','TRANSIT LOCK'],'#202e34','#ebdec0',7.935,3.63,0,2.6,.88,Math.PI/2);
  stencil(group,['CARGO','LIFT 02'],'#a35a20','#fff1c8',along(5.5),.67,across(7)+1.846,1.15,.47);
  const parts=assembly(group,library);
  infrastructure(parts,data);
  parts.finish();
  return group;
}
