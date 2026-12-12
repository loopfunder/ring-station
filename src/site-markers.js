// Docking gantries that mark sectors being built right now. Every gantry is made of scaled copies
// of one shared unit box (the pulsing beacon has its own small box), so gantries can come and go
// with the live feed without allocating, or leaking, GPU geometry.
import * as THREE from '../vendor/three.mjs';

const BEACON_SIZE = 1.2;

export function createSiteMarkers() {
  const unitBox = new THREE.BoxGeometry(1, 1, 1);
  const beaconBox = new THREE.BoxGeometry(BEACON_SIZE, BEACON_SIZE, BEACON_SIZE);

  function box(mat, w, h, d, x, y, z) {
    const mesh = new THREE.Mesh(unitBox, mat);
    mesh.scale.set(w, h, d);
    mesh.position.set(x, y, z);
    return mesh;
  }

  // tf: { x, z, rotY } of the berth. The viewer spins and pulses userData.beacon.
  function gantry(tf, mat, floorY = 0) {
    const g = new THREE.Group();
    g.position.set(tf.x, floorY, tf.z);
    g.rotation.y = tf.rotY;
    for (const sx of [-11.5, 11.5]) {
      for (const sz of [-6.5, 6.5]) g.add(box(mat, 0.6, 11.5, 0.6, sx, 5.75, sz));
      g.add(box(mat, .6, .6, 13.6, sx, 11.3, 0));
    }
    g.add(box(mat, .44, 1.1, .44, 0, 12.25, 0));
    g.add(box(mat, 23.6, 0.7, 0.7, 0, 11.5, 0));
    const beacon = new THREE.Mesh(beaconBox, mat);
    beacon.position.set(0, 13.0, 0);
    g.add(beacon);
    g.userData = { beacon };
    return g;
  }

  return {
    gantry,
    geometries: () => [unitBox, beaconBox],
    dispose() {
      unitBox.dispose();
      beaconBox.dispose();
    },
  };
}
