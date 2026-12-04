export const BERTH_COUNT = 60;
export const RING_RADIUS = 230;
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
  const r = RING_RADIUS + 16;
  const widthFit = r / tanH;
  // the near rim sits lower on screen and closer to the camera than the centre
  const heightFit = (r * Math.cos(polar)) / tanV + r * Math.sin(polar);
  return Math.max(widthFit, heightFit) * 1.06;
}
