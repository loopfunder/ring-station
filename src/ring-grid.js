export const BERTH_COUNT = 60;
// The inner edge of a six-degree sector needs the entire allowed X
// span at Z = -7.2. A 25 mm margin on each side leaves room for the seam.
export const RING_RADIUS = 7.2 + (12.2 + .025) / Math.tan(Math.PI / BERTH_COUNT);
export const MODULE_LENGTH = 24;

export function berthTransform(id) {
  const n = Number(String(id).replace(/^m/, ''));
  const idx = Number.isFinite(n) ? (n - 1) : 0;
  // Place m060 adjacent to m001 at the front hero arc!
  const angle = (idx * 2 * Math.PI) / BERTH_COUNT;
  return {
    index: idx,
    angle,
    x: Math.sin(angle) * RING_RADIUS,
    z: Math.cos(angle) * RING_RADIUS - RING_RADIUS,
    rotY: angle,
  };
}

// Orbit distance from the ring centre at which the whole ring fits a viewport of the given
// aspect ratio. polar is the camera angle from straight above, fovDeg the vertical field of view.
export function overviewDistance(aspect, fovDeg = 42, polar = 1.04) {
  const a = Number.isFinite(aspect) && aspect > 0 ? aspect : 16 / 9;
  const tanV = Math.tan((fovDeg * Math.PI) / 360);
  const tanH = tanV * a;
  // Include the outboard solar collectors and the perspective spread
  // of the near arc, which is widest just forward of the centreline.
  const r = RING_RADIUS + 34;
  const widthFit = Math.hypot(r / tanH, r * Math.sin(polar));
  // the near rim sits lower on screen and closer to the camera than the centre
  const heightFit = (r * Math.cos(polar)) / tanV + r * Math.sin(polar);
  return Math.max(widthFit, heightFit) * 1.06;
}

// Preserve the flange datum of each GLTF. Adjust the docking shoe underneath
// instead of moving the accepted model vertically to a common shelf.
export function dockingProfile(bounds) {
  const valid = Array.isArray(bounds?.min) && Array.isArray(bounds?.max)
    && bounds.min.length === 3 && bounds.max.length === 3
    && bounds.min.every((x, i) => Number.isFinite(x) && Number.isFinite(bounds.max[i]) && bounds.max[i] > x);
  const min = valid ? bounds.min : [-12, -2, -7];
  const max = valid ? bounds.max : [12, 12, 7];
  const keel = -3.25;
  return {
    center: min.map((n, i) => (n + max[i]) / 2),
    half: min.map((n, i) => (max[i] - n) / 2),
    height: max[1] - min[1],
    padY: (keel + min[1]) / 2,
    padHeight: min[1] - keel,
  };
}

// Fit all eight corners of this specific berth. Keep the upper strip free
// for the maker plate and allow less horizontal padding on narrow screens.
export function berthCamera(profile, aspect, fovDeg = 42) {
  const theta = -.52;
  const polar = 1.075;
  const tan = Math.tan(fovDeg * Math.PI / 360);
  const horizontal = tan * Math.max(.1, aspect) * .88;
  const [hw, hh, hd] = profile.half;
  let distance = 26;
  for (const x of [-hw, hw]) for (const y of [-hh, hh]) for (const z of [-hd, hd]) {
    const side = Math.cos(theta) * x - Math.sin(theta) * z;
    const forward = Math.sin(theta) * x + Math.cos(theta) * z;
    const up = y * Math.sin(polar) - forward * Math.cos(polar);
    const depth = forward * Math.sin(polar) + y * Math.cos(polar);
    distance = Math.max(distance, depth + Math.abs(side) / horizontal,
      depth + Math.abs(up) / (tan * (up > 0 ? .72 : .84)));
  }
  return { distance, theta, polar };
}

// Resolve the centres of two opposed flange ends into radial and
// tangential coordinates about their common six-degree boundary.
export function berthConnector(before, left, right) {
  const half = Math.PI / BERTH_COUNT;
  const angle = before.angle + half;
  const r = RING_RADIUS * Math.cos(half) + (left + right) * Math.sin(half) / 2;
  const offset = (left - right) * Math.cos(half) / 2;
  return {
    x: r * Math.sin(angle) + offset * Math.cos(angle),
    z: r * Math.cos(angle) - offset * Math.sin(angle) - RING_RADIUS,
    angle,
    length: 2 * RING_RADIUS * Math.sin(half) - (left + right) * Math.cos(half),
  };
}
