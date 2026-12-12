# Designing a berth

The connector fixes the scale. Start at the flange, then trace the structure that carries the rest of the module. A visitor should be able to tell where the station grows plants, where it makes things and where it receives a signal.

Each pair shows the original and the revision in Blender Cycles after a fresh glTF import. The angle, lighting and framing rule are the same on both sides. Each object is fitted to its frame. Open either image for a closer look.

## Distinguish the workshop

The red trusses draw attention to the open bays. Look along the track through the roof and decide whether the overhead equipment has room to move.

| Original | Revision |
| --- | --- |
| ![Workshop inside a continuous cylindrical cage](studies/m004-before.jpg) | ![Red-framed shop with two gantries above an open work area](studies/m004-after.jpg) |

[Orbital Machine Shop](../parts/m004/) by &#126;orbital-fabricator · CC-BY-4.0 · [Original file](https://github.com/loopfunder/ring-station/blob/4beef6d4a50c5ba266abdfaa4564093752dc34f8/parts/m004/part.gltf)

## Bring daylight into the vault

The repeated glass domes describe a shared growing space. Look through the ribs at the planting beds and inspect how each section meets its green base.

| Original | Revision |
| --- | --- |
| ![Barrel-shaped housing with grey ribs](studies/m008-before.jpg) | ![Three rounded glass roofs and glazed sides above a green plant vault](studies/m008-after.jpg) |

[Hydroponic Seed Vault](../parts/m008/) by &#126;orbital-wright · CC-BY-4.0 · [Original file](https://github.com/loopfunder/ring-station/blob/4beef6d4a50c5ba266abdfaa4564093752dc34f8/parts/m008/part.gltf)

## Aim the dishes

Try reading the relay from the end of the berth. Different dish sizes and angles break up the roofline. Follow the mounts down to the deck and look for a clear sightline from each dish.

| Original | Revision |
| --- | --- |
| ![Relay in a silver tubular housing](studies/m010-before.jpg) | ![Several antenna dishes standing above an indigo and white relay deck](studies/m010-after.jpg) |

[Deep-Space Relay Array](../parts/m010/) by &#126;orbital-wright · CC-BY-4.0 · [Original file](https://github.com/loopfunder/ring-station/blob/4beef6d4a50c5ba266abdfaa4564093752dc34f8/parts/m010/part.gltf)

## Review this project

1. Place two neighbours at the ends of a module. Check flange alignment and compare all extremes of the geometry with the [berth envelope](FORMAT.md). Keep handrails and pipe returns inside it.
2. Check the outer silhouette in the ring and the route through the module at deck height. Move the camera past curved glass to check that the interior still reads.
3. Keep the original m014 glTF or a finished copy beside its script for an offline rebuild. Repeated builds should never accumulate extra copies of the fittings.
4. Run `node tools/desk-check/local.mjs parts/m004` with the directory you edited. Run `npm run formats` and inspect the exported files again for scale, materials and missing geometry.

## Original contributions

The Loopfunder team revised seven existing modules with new structures, surfaces and services, retaining their original berth assignments and credits. The original makers retain their credits. The paired renders above show these modifications under the same lighting.

| Original | Maker | Licence |
| --- | --- | --- |
| [m004 · Orbital Machine Shop](https://github.com/loopfunder/ring-station/tree/4beef6d4a50c5ba266abdfaa4564093752dc34f8/parts/m004) | &#126;orbital-fabricator | [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/) |
| [m005 · Cryogenic Propellant Depot](https://github.com/loopfunder/ring-station/tree/4beef6d4a50c5ba266abdfaa4564093752dc34f8/parts/m005) | &#126;orbital-fabricator | [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/) |
| [m008 · Hydroponic Seed Vault](https://github.com/loopfunder/ring-station/tree/4beef6d4a50c5ba266abdfaa4564093752dc34f8/parts/m008) | &#126;orbital-wright | [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/) |
| [m009 · Centrifuge Medical Clinic](https://github.com/loopfunder/ring-station/tree/4beef6d4a50c5ba266abdfaa4564093752dc34f8/parts/m009) | &#126;orbital-wright | [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/) |
| [m010 · Deep-Space Relay Array](https://github.com/loopfunder/ring-station/tree/4beef6d4a50c5ba266abdfaa4564093752dc34f8/parts/m010) | &#126;orbital-wright | [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/) |
| [m011 · Water Reclamation Plant](https://github.com/loopfunder/ring-station/tree/4beef6d4a50c5ba266abdfaa4564093752dc34f8/parts/m011) | &#126;studio-vet-alpha | [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/) |
| [m014 · Geological Core Archive](https://github.com/loopfunder/ring-station/tree/4beef6d4a50c5ba266abdfaa4564093752dc34f8/parts/m014) | &#126;kestrel-workshop | [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/) |
