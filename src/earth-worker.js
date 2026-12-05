// Paints the procedural Earth off the main thread (see earth-texture.js).
import { paintEarth } from './earth-texture.js';

self.onmessage = (e) => {
  const size = Number(e.data?.size) || 1024;
  const data = paintEarth(size, { seed: e.data?.seed });
  self.postMessage({ size, data }, [data.buffer]);
};
