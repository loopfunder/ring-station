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
