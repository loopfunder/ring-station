import test from 'node:test';
import assert from 'node:assert/strict';
import {
  EARTH_REACH_DEG,
  earthDirection,
  earthTextureSize,
  earthUv,
  paintEarth,
  paintEarthRows,
} from '../src/earth-texture.js';

const close = (a, b, eps = 1e-9) => Math.abs(a - b) < eps;

test('the texture is a stereographic cap: top of the globe in the middle, the reach at the rim', () => {
  assert.deepEqual(earthUv(0, 920, 0), [0.5, 0.5]);
  const t = (EARTH_REACH_DEG * Math.PI) / 180;
  const [u, v] = earthUv(Math.sin(t), Math.cos(t), 0);
  assert.ok(close(u, 1, 1e-9) && close(v, 0.5), 'the reach lands on the edge of the disk');
  for (const [x, y, z] of [[0, -1, 0], [0.2, -0.97, 0.1], [1, -0.5, -1]]) {
    const [a, b] = earthUv(x, y, z);
    assert.ok(a >= 0 && a <= 1 && b >= 0 && b <= 1, 'the unseen underside stays inside the texture');
  }
  for (const [x, y, z] of [[0.3, 0.9, -0.2], [-0.7, 0.2, 0.5], [0.05, 0.99, 0.05]]) {
    const len = Math.hypot(x, y, z);
    const [a, b] = earthUv(x, y, z);
    const [nx, ny, nz] = earthDirection(a, b);
    assert.ok(close(nx, x / len, 1e-9) && close(ny, y / len, 1e-9) && close(nz, z / len, 1e-9), 'uv and direction invert each other');
  }
});

test('the planet has oceans, continents and clouds with fine detail, the same every visit', () => {
  const rim = paintEarth(64);
  const corner = [rim[0], rim[1], rim[2]];
  assert.ok(corner[2] > corner[0] + 60, 'past the reach the texture is hazy sky blue');
  const size = 256;
  const img = paintEarth(size);
  assert.equal(img.length, size * size * 4);
  let ocean = 0;
  let cloud = 0;
  let land = 0;
  let n = 0;
  for (let i = 0; i < img.length; i += 4) {
    assert.equal(img[i + 3], 255, 'opaque');
    const px = (i / 4) % size;
    const py = Math.floor(i / 4 / size);
    const ny = earthDirection((px + 0.5) / size, (py + 0.5) / size)[1];
    if (Math.acos(ny) > (55 * Math.PI) / 180) continue; // the hazy rim is all sky colour
    n += 1;
    const [r, g, b] = [img[i], img[i + 1], img[i + 2]];
    if (r > 200 && g > 200 && b > 200) cloud += 1;
    else if (b > r + 25) ocean += 1;
    else land += 1;
  }
  assert.ok(ocean / n > 0.35 && ocean / n < 0.75, `ocean ${ocean / n}`);
  assert.ok(land / n > 0.12 && land / n < 0.5, `land ${land / n}`);
  assert.ok(cloud / n > 0.04 && cloud / n < 0.35, `cloud ${cloud / n}`);

  // Not a few flat blobs: neighbouring texels keep changing, and there are many distinct tones.
  const lum = (i) => 0.3 * img[i] + 0.59 * img[i + 1] + 0.11 * img[i + 2];
  let edges = 0;
  const colors = new Set();
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const i = (y * size + x) * 4;
      colors.add(((img[i] >> 3) << 10) | ((img[i + 1] >> 3) << 5) | (img[i + 2] >> 3));
      if (x < size - 1 && Math.abs(lum(i) - lum(i + 4)) > 4) edges += 1;
    }
  }
  assert.ok(edges / (size * (size - 1)) > 0.15, `edge density ${edges / (size * (size - 1))}`);
  assert.ok(colors.size > 300, `${colors.size} tones`);

  assert.deepEqual(paintEarth(64), paintEarth(64), 'deterministic');
  assert.notDeepEqual(paintEarth(64, { seed: 3 }), paintEarth(64), 'the seed changes the planet');
});

test('painting in slices gives the same picture as painting at once', () => {
  const size = 64;
  const sliced = new Uint8ClampedArray(size * size * 4);
  for (let y = 0; y < size; y += 9) paintEarthRows(sliced, size, y, Math.min(size, y + 9));
  assert.deepEqual(sliced, paintEarth(size));
});

test('texture size follows the device class and the GPU limit', () => {
  assert.equal(earthTextureSize({ tier: 'desktop', maxTextureSize: 16384 }), 2048);
  assert.equal(earthTextureSize({ tier: 'mobile', maxTextureSize: 16384 }), 1536);
  assert.equal(earthTextureSize({ tier: 'mobile-low', maxTextureSize: 4096 }), 1024);
  assert.equal(earthTextureSize({ tier: 'desktop', maxTextureSize: 1024 }), 1024);
});
