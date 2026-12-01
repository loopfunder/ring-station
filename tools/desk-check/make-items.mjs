import { mkdirSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { moduleId } from '../../src/station.js';

const tiers = [
  {
    name: 'starter', points: 1,
    spec: { maxShapes: 8, minSolidCells: 32, minRouteCells: 12, minSideCells: 5, minSections: 3, minLanes: 3, minLevels: 2, minDistance: 12 },
    effort: { minutes: 6, model: 'light', why: 'Sketch one service pocket, fit the supporting boxes and check the section changes.' },
  },
  {
    name: 'standard', points: 3,
    spec: { maxShapes: 12, minSolidCells: 48, minRouteCells: 14, minSideCells: 8, minSections: 4, minLanes: 4, minLevels: 3, minDistance: 16 },
    effort: { minutes: 15, model: 'standard', why: 'Plan a real deck detour, then fit a three-level structure without shortening the route.' },
  },
  {
    name: 'showcase', points: 6,
    spec: { maxShapes: 24, minSolidCells: 64, minRouteCells: 16, minSideCells: 12, minSections: 6, minLanes: 5, minLevels: 4, minDistance: 20 },
    effort: { minutes: 30, model: 'heavy', why: 'Iterate on the deck, four-level supports and changing profiles while comparing the layout with occupied berths.' },
  },
];

const commissions = [
  ['Tool Lockup', 'Give the tool crib a deep shelf with a lower return ledge and a deck pocket beside it. A mechanic should be able to stop at the shelf while the rest of the crew walks through.'],
  ['Signal Porch', 'Step the roof back from a projecting signal head and widen the deck beneath its eave. Passing crews should be able to pick out the relay porch from outside the ring.'],
  ['Crew Nook', 'Fold two short walls around a recess on one side of the passage and leave its mouth open to the deck. The cutaway should show where an off-duty crew can sit together.'],
  ['Cargo Kiosk', 'Draw a freight counter with a thick receiving end and a narrower shelf for collection. Widen the aisle at the receiving end so a crate can wait clear of through traffic.'],
  ['Suit Lockers', 'Set tall storage bays along a changing aisle and break their upper edge with a shorter fitting bench. A wider patch of deck gives the next crew room to suit up.'],
  ['Galley Counter', 'Turn a serving counter around a pocket of deck and carry a short hood over the cooking end. Let the queue widen near the counter before it rejoins the ring.'],
  ['Survey Post', 'Build a narrow instrument pier that rises toward an exposed sighting head. Set the observation deck alongside the pier so the sight line reads clearly in cutaway.'],
  ['Quiet Carrel', 'Shelter a reading bay behind a short return wall and step its canopy down toward the entrance. A passerby should see the entrance before they see the desk.'],
  ['Parcel Rack', 'Hang shelves of different depths beside a sorting platform and leave room at one end for a handcart. Small deliveries get a place to wait off the station thoroughfare.'],
  ['Battery Alcove', 'Seat a bank of cells against a flange and step the service rail back where the deck widens. Give the crew a clear approach to the bank from the through passage.'],
  ['Weather Relay', 'Run the deck around a receiver mast and extend a shorter sensor arm across the turn. From outside, the stepped array marks the berth where incoming observations reach the ring.'],
  ['Water Exchange', 'Route the aisle between the header and a staggered pair of pump housings. Include a service landing where a technician can reach the manifold without blocking circulation.'],
  ['Sample Library', 'Wrap a browsing aisle around a bank of specimen drawers and step the shelves down at its end. A separate patch of floor gives visiting researchers space to lay out a tray.'],
  ['Courier Hold', 'Turn the passage past a sorting island and set a taller despatch rack against the far side. Give incoming couriers a layover pocket clear of the next departure.'],
  ['Optics Bench', 'Keep a long optical rail clear of foot traffic by bending the passage around its working end. Raise a short hood above the alignment station so the work surface reads in profile.'],
  ['Seed Archive', 'Arrange cold-storage cabinets around a recessed inspection table and vary their upper edges. Use the turn in the deck to separate seed retrieval from the station walkway.'],
  ['Field Clinic', 'Offset the passage beside a screened examination bay with a shorter triage counter at its mouth. Leave a broad landing for patients waiting to enter the bay.'],
  ['Cable Junction', 'Bring cable trays in at different heights and gather them into a branching run above a service pocket. The deck bend should give a technician access to the junction.'],
  ['Spectral Lab', 'Place a stepped instrument housing beside a dark observing recess and wrap the route past its entrance. The cutaway should show where a sample enters and where the observer stands.'],
  ['Air Exchange', 'Set intake and return plenums on different levels with a recessed service face between them. Turn the circulation deck past that face so crews can reach the filters.'],
  ['Flight Control', 'Build a bank of consoles facing a raised display spine, with room for a watch officer behind the stations. Carry the main route around the control floor so the watch stays together during a shift change.'],
  ['Long Range Array', 'Taper a tall receiver backbone into a sequence of shorter collector arms. The offset inspection route should reach a service platform beneath the array without cutting through the mast.'],
  ['Refit Hangar', 'Span a recessed repair bay with a travelling beam and step its supports back at the loading end. Route pedestrians around the work floor so a visitor can trace a craft through the hangar.'],
  ['Botany Atrium', 'Group planting terraces beneath a roof that rises over the tallest bed and drops above a potting area. Wind the deck past the beds and leave a widening where gardeners can turn a cart.'],
  ['Traffic Exchange', 'Set a tall dispatch island between an arrival apron and a quieter waiting pocket. Make the route turn around the island so entering crews get a clear view of the transfer floor.'],
  ['Thermal Plant', 'Build a heat exchanger with graduated fins carried by a deep header and a lower return manifold. Give the crew a winding inspection deck with room beside the hot end.'],
  ['Telescope Hall', 'Cradle a long stepped telescope tube above an observing platform and recess the instrument end into its mount. Take the public deck around the platform so visitors can see the full length of the tube.'],
  ['Fabrication Bay', 'Divide the build floor into stock storage, a forming bed and an overhead handling rail. Bend the walking route past the workstations in order and widen it at the loading end.'],
  ['Rescue Dispatch', 'Set equipment banks around an open muster floor and raise a signal bridge above its entrance. The flanges should lead crews past the dispatch bench and out to the staging apron.'],
  ['Transit Forum', 'Shape a gathering court with a broad floor, tiered gallery walls and a roofline that opens above its center. Carry the through route around the court so a station meeting can fill the middle.'],
];

function requirements(spec) {
  return [
    'Join both flanges and all deck cells, with two clear levels above every walkable cell.',
    `Keep the shortest through route at least ${spec.minRouteCells} cells long. Add at least ${spec.minSideCells} floor cells beyond that length.`,
    `Fit 1 to ${spec.maxShapes} boxes inside the envelope. Fill at least ${spec.minSolidCells} solid cells without overlaps.`,
    `Attach every solid group to a flange by shared faces. Occupy at least ${spec.minLanes} lanes and ${spec.minLevels} heights with solids.`,
    `Give the solid structure at least ${spec.minSections} different nonempty cross-sections along the berth.`,
    `Allow at least ${spec.minDistance}% layout distance across reflections, or the other berth’s minimum if higher.`,
  ];
}

export function makeItems() {
  return commissions.map(([title, summary], index) => {
    const { name: tier, points, spec, effort } = tiers[Math.floor(index / 10)];
    const item_id = moduleId(4 + index);
    const slot_path = `modules/${item_id}.json`;
    const needs = requirements(spec);
    return {
      item_id, title,
      brief: `${summary} This ${tier} berth needs a ${spec.minRouteCells}-cell or longer through route and at least ${spec.minSections} distinct solid cross-sections. Read docs/QUALITY.md and docs/FORMAT.md before adding ${slot_path}.`,
      acceptance: `${needs.join(' ')} Run node tools/desk-check/local.mjs ${slot_path}.`,
      points, slot_path, check_kind: 'auto', depends_on: [],
      spec: { ...spec },
      detail: { summary, tier, effort: { ...effort }, preview: `thumbs/slot-${item_id}.svg`, needs },
    };
  });
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const dir = new URL('../../desk/items/', import.meta.url);
  mkdirSync(dir, { recursive: true });
  for (const item of makeItems()) {
    writeFileSync(new URL(`${item.item_id}.json`, dir), `${JSON.stringify(item, null, 2)}\n`);
  }
}
