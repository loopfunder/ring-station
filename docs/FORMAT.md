# Ring Station module format

Contribute one file, at the exact `slot_path` of your open work item. For
example, `desk/items/m004.json` assigns `modules/m004.json` and a pull request
titled `m004`. The ring has 60 berths from `m001` to `m060`. The three founding modules and the showcase at m060 occupy reserved berths. These four berths stay reserved if cleared. The checker reads a berth's limits from the base
`desk/items/<id>.json` or `desk/seed-spec.json` for a seed.

## Format illustration

This former warm-up illustrates the file layout. Its one canopy fills 12 solid cells and has only one cross-section. A starter needs 32 solid cells and three sections. [Quality limits and passing designs](QUALITY.md)

```json
{
  "id": "m004",
  "title": "Tool Lockup",
  "floor": [
    "...#...",
    "...#...",
    "...##..",
    "...#...",
    "...##..",
    "...#...",
    "...#...",
    "...#...",
    "...#...",
    "...#...",
    "...#...",
    "...#..."
  ],
  "shapes": [
    { "at": [1, 3, 2], "size": [6, 1, 2], "material": "cobalt" }
  ]
}
```

## Coordinates and fields

Each berth is a 6° sector made from **12 slices** of 0.5° each. There are
**7 radial lanes** from the inside to the outside, and **4 solid levels**
above the deck. The renderer fits each cell between two angular faces, two
radial boundaries and two horizontal levels. All faces meet along shared
vertices. Radial and vertical increments are 1.4 display units, and the
centerline radius is 150. The circular outline is faceted at 0.5° steps.

| Field | Value |
| --- | --- |
| `id` | The berth ID, exactly the file basename without `.json`. |
| `title` | 1–60 characters. Use ASCII letters, digits, spaces, apostrophes and hyphens, opening and ending with a letter or digit. |
| `floor` | Twelve seven-character strings, one per slice from flange A to B. A `#` declares a walkable floor slab spanning height −1 to 0. A `.` leaves that lane without a floor slab. |
| `shapes` | A count of solid cell boxes from 1 to the assigned berth's `maxShapes`. Each box has the three fields below. |

| Box field | Value |
| --- | --- |
| `at` | Three plain decimal integers `[slice, lane, height]` for the first occupied cell. Slices usable by boxes are 1–10, lanes 0–6, heights 0–3. |
| `size` | Three positive plain decimal integers `[slices, lanes, levels]`. A box occupies coordinates from `at` inclusive through `at + size` exclusive along each axis. |
| `material` | One of `alloy`, `graphite`, `cobalt`, `ice`, `amber`, `copper`, `jade` or `iris`. |

All fields in the tables are required. The file allows no other fields,
duplicate keys, or keys named `__proto__`, `constructor` or `prototype`.
Use integer literals with no fractional or exponent notation, within
JavaScript's safe integer range. The file must be valid UTF-8 JSON without a
byte order mark or raw NUL, at most 32,768 bytes, and at most four nested
containers including the outer object. Its shape vocabulary does not accept
URLs, markup, assets, scripts or arbitrary material values.

## What passes

- **The same ends.** Floor rows 0 and 11 must both be `...#...`. The renderer
  supplies matching fixed frames on those two slices. Each has side columns
  on lanes 2 and 4 from height −1 to 3, and a lintel on lane 3 from height 2
  to 3. Boxes occupy only slices 1 through 10.
- **A clear passage.** Every `#` must leave its whole lane unoccupied at both
  heights 0 and 1. Starting on lane 3 at flange A, edge-sharing steps must
  reach flange B and every other floor cell. Corners do not count. The
  shortest flange route, measured in floor cells including both ends, must
  meet or exceed `minRouteCells`.
- **Solid geometry.** A box must stay in the envelope and cannot overlap
  another box. Each group of solid cells must connect by full faces to at
  least one fixed flange. A corner or edge alone provides no attachment.
  The boxes must fill at least `minSolidCells` distinct cells. The shape
  count and solid volume exclude the floor slabs and fixed frames.
- **A new layout.** The checker compares the entire floor and solid occupancy
  with every merged module. It ignores berth, title, material, box order
  and how the solids are split into boxes. It considers four equivalent
  orientations: unchanged, A and B exchanged (reverse the 12 slices), inner
  and outer lanes exchanged (reverse each seven-cell row), and both exchanges
  together. Rotation around the station changes the berth without changing
  local coordinates. Arbitrary shifts, vertical inversion and exchanging
  slice and radial axes break the fixed-flange coordinate contract.
- **One addition.** The pull request adds just the assigned regular
  `modules/<id>.json` file, with the item ID as its title. The CI gate checks
  path, file mode (100644) and base state. The local check also checks the
  executable bit. CI trims surrounding whitespace from the PR title. Only
  the desk can submit a removal, on a removal branch naming the same berth.

| Berths | Points | Max shapes | Min solid cells | Min shortest route |
| --- | ---: | ---: | ---: | ---: |
| `m004`–`m013` | 1 | 8 | 32 | 12 |
| `m014`–`m023` | 3 | 12 | 48 | 14 |
| `m024`–`m033` | 6 | 24 | 64 | 16 |

## Check and preview

```sh
node tools/desk-check/local.mjs modules/m004.json
npm run registry -- --no-history
npm run serve
```

The local check uses the same rules as CI with the work items and modules in
your checkout. CI also verifies the pull request's changed files, title, and
base state. The generated index includes your local file for preview. Open
[berth m004](http://localhost:8080/#m004) and use **Cutaway** to see its deck.

Start by drawing the deck. For a higher-tier berth, leave a gap in the
straight center line and shift the route one or two lanes before returning
to the center. Make the bend before adding any side space. A side spur
cannot lengthen the shortest route, and a shortcut can undo a detour. Place
a first solid at height 2 next to a flange lintel, or connect to the flange
side at its matching lane and height. Build outward from that solid so
everything attaches by faces. Use a restrained material palette and vary
the silhouette. The teaching modules show a broad concourse, an offset garden and a crane dock. The archived Farwatch Array retains its founding geometry.
