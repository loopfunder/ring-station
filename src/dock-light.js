import * as T from '../vendor/three/three.module.js';

// Build a small, linear-light reflection map. Long luminous strips catch the
// lips of the painted panels and curled steel cables as the camera orbits.
export function reflectionField() {
  const width=128, height=64;
  const pixels=new Uint16Array(width*height*4);
  for(let y=0;y<height;y++) for(let x=0;x<width;x++) {
    const u=x/width,v=y/height;
    const softbox=(cx,cy,w,h)=>Math.exp(-(((u-cx)/w)**4+((v-cy)/h)**4));
    const warm=softbox(.64,.67,.13,.075);
    const cool=softbox(.18,.51,.09,.18)+softbox(.87,.50,.025,.23);
    const sky=.08+.18*v;
    const values=[sky+warm*3.6+cool*.9, sky*1.22+warm*2.9+cool*1.7,sky*1.55+warm*2.2+cool*2.8,1];
    for(let c=0;c<4;c++) pixels[4*(y*width+x)+c]=T.DataUtils.toHalfFloat(values[c]);
  }
  const map=new T.DataTexture(pixels,width,height,T.RGBAFormat,T.HalfFloatType);
  map.mapping=T.EquirectangularReflectionMapping;
  map.needsUpdate=true;
  return map;
}

// Static falloff avoids a full-screen post-processing pass on phones.
export function dockLamps(dock) {
  const size=64, pixels=new Uint8Array(size*size*4);
  for(let y=0;y<size;y++) for(let x=0;x<size;x++){
    const r=Math.hypot(x+0.5-size/2,y+0.5-size/2)/(size/2);
    const glow=Math.exp(-r*r*14)*.3+Math.exp(-r*r*65)*.44;
    pixels.set([255,255,255,Math.round(255*glow)],(y*size+x)*4);
  }
  const map=new T.DataTexture(pixels,size,size);
  map.magFilter=T.LinearFilter;
  map.needsUpdate=true;
  function glow(x,y,z,size,color) {
    const lamp=new T.Sprite(new T.SpriteMaterial({map,color,transparent:true,
      depthWrite:false,blending:T.AdditiveBlending,toneMapped:false}));
    lamp.position.set(x,y,z);
    lamp.scale.setScalar(size);
    dock.add(lamp);
  }
  for(const x of [-2.7,.20,3.1]) glow(x,3.76,5.16,.48,'#a8eaff');
  for(const [x,y] of [[4.58,7.83],[.65,10.83],[-4.58,8.83]]) glow(x,y,6.52,.95,'#ffe7a7');
  for(const x of [-2.80,2.92]){
    const light=new T.PointLight('#77d9ff',11.5,6,2);
    light.position.set(x,2.56,3.2);
    dock.add(light);
  }
  const service=new T.PointLight('#ffbb70',15,7,2);
  service.position.set(5.24,.80,.37);
  dock.add(service);
}
