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
