import { mkdirSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { moduleId } from '../../src/station.js';

const tiers = [
  {
    points: 10,
    spec: { maxShapes: 8, minSolidCells: 12, minRouteCells: 12 },
    guide: 'A warm-up. Start with a straight center deck. Try a simple band of roof or trim, then give the module its own outline.',
    titles: ['Tool Lockup', 'Signal Porch', 'Crew Nook', 'Cargo Kiosk', 'Suit Lockers', 'Galley Counter', 'Survey Post', 'Quiet Carrel', 'Parcel Rack', 'Battery Alcove'],
  },
  {
    points: 20,
    spec: { maxShapes: 12, minSolidCells: 18, minRouteCells: 14 },
    guide: 'Route the deck one lane away from the center and back. Leave a gap in the original center line so the bend is real. Build a recognizable silhouette around it.',
    titles: ['Weather Relay', 'Water Exchange', 'Sample Library', 'Courier Hold', 'Optics Bench', 'Seed Archive', 'Field Clinic', 'Cable Junction', 'Spectral Lab', 'Air Exchange'],
  },
  {
    points: 30,
    spec: { maxShapes: 24, minSolidCells: 24, minRouteCells: 16 },
    guide: 'Design a deeper detour. Shifting two lanes from the center and returning adds four steps. Shape the roof and frame so the change in direction reads in the cutaway.',
    titles: ['Flight Control', 'Long Range Array', 'Refit Hangar', 'Botany Atrium', 'Traffic Exchange', 'Thermal Plant', 'Telescope Hall', 'Fabrication Bay', 'Rescue Dispatch', 'Transit Forum'],
  },
];

export function makeItems() {
  return tiers.flatMap(({ points, spec, guide, titles }, tier) => titles.map((title, i) => {
    const item_id = moduleId(4 + tier * 10 + i);
    const slot_path = `modules/${item_id}.json`;
    return {
      item_id, title,
      brief: `Design a ${title.toLowerCase()} for berth ${item_id}. ${guide} Use docs/FORMAT.md and add only ${slot_path}.`,
      acceptance: `Connect both flanges and all floor cells with open two-cell headroom. The shortest flange route must have at least ${spec.minRouteCells} floor cells. Use 1 to ${spec.maxShapes} non-overlapping shapes totaling at least ${spec.minSolidCells} solid cells. Keep solids inside the envelope and joined by faces to the fixed flanges. The floor and solid layout must differ from every merged module up to the documented symmetries. Run node tools/desk-check/local.mjs ${slot_path}.`,
      points, slot_path, check_kind: 'auto', depends_on: [],
      spec: { ...spec },
    };
  }));
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const dir = new URL('../../desk/items/', import.meta.url);
  mkdirSync(dir, { recursive: true });
  for (const item of makeItems()) {
    writeFileSync(new URL(`${item.item_id}.json`, dir), `${JSON.stringify(item, null, 2)}\n`);
  }
}
