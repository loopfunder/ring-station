import * as T from '../vendor/three/three.module.js';

// Chamfered pressure cabin, built from a single extruded cross section.
function casing(parent,points,depth,material,position,bevel) {
  const outline=new T.Shape(points.map(([x,y])=>new T.Vector2(x,y)));
  const g=new T.ExtrudeGeometry(outline,{depth,bevelEnabled:true,bevelThickness:bevel,
    bevelSize:bevel,bevelSegments:2,curveSegments:1});
  const m=new T.Mesh(g,material);
  m.position.set(...position);
  m.castShadow=m.receiveShadow=true;
  parent.add(m);
}

export function bridge(group,p,mats) {
  const outline=[[-2.38,-.36],[-1.99,-.7],[1.99,-.7],[2.38,-.36],[2.20,.45],[1.93,.66],[-1.93,.66],[-2.20,.45]];
  casing(group,outline,1.12,mats.shell,[.25,5.55,3.70],.09);
  const glass=[[-2.10,-.13],[-1.85,-.34],[1.85,-.34],[2.10,-.13],[1.96,.30],[-1.96,.30]];
  casing(group,glass,.13,mats.black,[.25,5.64,4.83],.045);
  casing(group,glass.map(([x,y])=>[x*.965,y*.8]),.035,mats.glass,[.25,5.66,4.995],.02);
  for(let k=0;k<4;k++) {
    const x=-1.17+k*.95;
    p.box('lamp',x,5.82,5.044,.77,.037,.023);
    p.box('black',x+.46,5.64,5.06,.068,.53,.09);
    for(let j=0;j<3;j++) p.box(j===2?'work':'steel',x-.3+j*.11,5.49,5.045,.07,.031,.016);
  }
  p.box('light',.25,6.27,4.23,3.91,.1,1.18);
  for(const x of [-1.18,1.64]) {
    p.box('black',x,6.36,4.14,.75,.13,.61);
    for(let k=0;k<7;k++) p.box('steel',x-.29+k*.096,6.436,4.14,.045,.04,.52);
  }
  p.box('orange',.25,5.0,4.99,2.95,.12,.07);
  // Recessed louvres and warning lamps in the outer jambs.
  for(const x of [-2.02,2.52]) {
    p.box('black',x,5.41,4.90,.23,.24,.12);
    p.box('work',x,5.43,4.97,.15,.09,.04);
  }
}

export function coolingBank(p) {
  for(const x of [-2.95,2.25]) {
    p.pipe('brass',[x,1.6,-4.25],[x,2.23,-5.68],.15);
    p.box('black',x,2.25,-6.38,4.72,.19,2.19);
    for(let i=0;i<13;i++){
      const u=x-2.13+i*.355;
      p.box('blue',u,2.40,-6.38,.29,.12,2.00);
      for(const z of [-7.1,-6.36,-5.68]) p.box('steel',u,2.468,z,.26,.019,.027);
    }
    for(const dx of [-2.32,2.32]) p.pipe('brass',[x+dx,2.41,-7.44],[x+dx,2.41,-5.31],.062);
  }
  // A low keel gives the cargo deck a ventilated underside and service tanks.
  for(const z of [.6,3.03]){
    p.pipe('black',[-5.7,-1.66,z],[5.8,-1.66,z],.16);
    p.pipe('steel',[-4.5,-2.83,z],[4.7,-2.83,z],.12);
    for(let i=0;i<7;i++){
      const a=-5.19+i*1.55;
      p.beam('steel',[a,-1.62,z],[a+.72,-2.79,z],.13);
      p.beam('brass',[a+.72,-2.79,z],[a+1.52,-1.62,z],.12);
    }
  }
  for(const x of [-3.15,.08,3.3]){
    p.pipe('steel',[x-1.17,-2.15,2.00],[x+1.17,-2.15,2.00],.65);
    for(const dx of [-1.18,1.18]) p.ball('light',x+dx,-2.15,2,.34,.65,.65);
    for(const dx of [-.8,.8]) p.pipe('black',[x+dx-.07,-2.15,2],[x+dx+.07,-2.15,2],.68);
  }
}

// The stencil is part of the equipment, set in its local tangent plane.
export function stencil(parent,lines,background,ink,x,y,z,w,h,turn=0) {
  if(typeof document==='undefined') return;
  const c=document.createElement('canvas'); c.width=640;c.height=180;
  const ctx=c.getContext('2d'); if(!ctx)return;
  ctx.fillStyle=background;ctx.fillRect(0,0,c.width,c.height);
  ctx.fillStyle=ink;ctx.textBaseline='middle';
  ctx.font='bold 88px Arial, sans-serif';ctx.fillText(lines[0],32,69,560);
  ctx.font='bold 22px monospace';ctx.fillText(lines[1],35,139,565);
  for(let i=0;i<10;i++)ctx.fillRect(480+i*11,122,3+(i%3),24);
  const texture=new T.CanvasTexture(c); texture.colorSpace=T.SRGBColorSpace;texture.anisotropy=4;
  const m=new T.Mesh(new T.PlaneGeometry(w,h),new T.MeshStandardMaterial({map:texture,roughness:.55,metalness:.19,polygonOffset:true,polygonOffsetFactor:-1}));
  m.position.set(x,y,z);m.rotation.y=turn;parent.add(m);
}
