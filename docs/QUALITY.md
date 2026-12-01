# Designing a Ring Station module

Draw a route from flange A to flange B. Mark where a crew member can step aside to work. Above it, sketch several slices through the equipment, looking along the direction of travel. A rack, pier or bridge should change those slices as a visitor walks past it. Read your berth’s brief for the activity those spaces should support.

| Requirement | Starter | Standard | Showcase |
| --- | ---: | ---: | ---: |
| Points | 1 | 3 | 6 |
| Maximum boxes | 8 | 12 | 24 |
| Minimum solid cells | 32 | 48 | 64 |
| Shortest route, including both ends | 12 | 14 | 16 |
| Additional walkable cells | 5 | 8 | 12 |
| Different nonempty hull cross-sections | 3 | 4 | 6 |
| Lanes containing hull | 3 | 4 | 5 |
| Heights containing hull | 2 | 3 | 4 |
| Minimum layout distance | 12% | 16% | 20% |

The published item’s base-branch spec sets the limits. The fixed end frames and deck slabs contribute no hull volume. Each deck cell needs two levels of clear headroom. All walkable cells must connect to the passage. Every solid assembly must touch a flange by a chain of shared faces. [Coordinate and file rules](FORMAT.md)

**Side space** is the number of walkable cells minus the length of the shortest flange route. A longer, single-file passage has zero side space. Pockets and parallel aisles can both add room. A shortcut may reduce the measured route, so check both numbers after changing the deck.

**Hull sections** are the seven-lane by four-level solid masks at interior slices 1 through 10. Identical slices count once. Empty slices, material changes and dividing one box into smaller boxes add no sections. A deeper tier calls for more structural transitions and uses more of the berth’s width and height.

**Layout distance** compares the deck and solid cells together. Divide the number occupied by just one layout by the number occupied by either layout, then multiply by 100. Both end floor squares count. Try all four end-for-end and inner-to-outer orientations and take the smallest distance. The larger of the two berths’ minimums applies. Archived references contribute geometry with no historical distance minimum. Changing the paint, box partitions, title or berth cannot increase the score.

## Six worked studies

| Tier | Passing module | Rejected shortcut |
| --- | --- | --- |
| Starter | Latchbank Tool Lockup pairs two equipment banks with overhead returns. Its 55 solid cells form four sections, and its 12-cell route leaves 11 side cells. [Study](../test/fixtures/modules/m004.json) | A single 80-cell roof over the same deck produces one section. This berth needs three. [Roof strip](../test/fixtures/modules/lazy-m004.json) |
| Standard | Isobar Weather Relay leaves working space around its offset instrument passage. Its 68 solid cells form eight sections beside a 14-cell route with 15 spare deck cells. [Study](../test/fixtures/modules/m014.json) | Strip the deck down to the 14-cell passage. The hull still fits, but the floor has zero of eight required side cells. [Reduced deck](../test/fixtures/modules/lazy-m014.json) |
| Showcase | Meridian Flight Control steps the equipment down beside a wide inner gallery. It has 87 solid cells, nine sections, four hull levels and 17 side cells. [Study](../test/fixtures/modules/m024.json) | The truncated command structure still has 69 solid cells and eight sections. It reaches only three of the four required levels. [Lower hull](../test/fixtures/modules/lazy-m024.json) |

## Checking a berth

Save your own design at the slot path in your item. From the project root, run the command below with that filename. Each rejection gives the first shortfall. After moving a wall, check headroom and route length again.

```sh
node tools/desk-check/local.mjs modules/m004.json
```

To run the worked studies without occupying a contribution slot, use the fixed calibration suite. A standalone design check against the modules currently in your checkout is also available.

```sh
node --test test/quality.test.mjs test/content.test.mjs
node tools/desk-check/module.mjs test/fixtures/modules/m014.json
```

The checker reads at most 32,768 bytes and 24 boxes per module. It traces at most 84 deck cells and 336 solid cells, with four and six neighbours per cell respectively. The craft pass examines 280 interior solid positions, building ten 28-bit sections. Each of at most 60 peer comparisons takes four alignments of 420 bits. The peer data and the exact-copy rule use the same occupancy grid.

## Founding modules and credit

Arrival Concourse and Tidal Garden teach starter and standard designs. The showcase crane dock at m060 demonstrates the new floor. Farwatch Array remains on view as a founding exhibit. The trusted base branch records the three original IDs, file digests and previous limits in [the archive](../desk/legacy.json). Only a byte-identical archived file can receive those limits when the registry or checker reads the existing collection. Submissions use the current item spec and still face comparison with the archived modules.

**Your name on a Ring Station module**

The station cutaway shows your public handle beside the accepted module where visitors can see inside its berth. The credit stays with that module and appears on your contributor page.
