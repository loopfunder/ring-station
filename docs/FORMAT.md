# Ring Station Rung 1 Module Format

Use the `parts/<id>/` directory for the berth on your ticket. Current specifications cover `m001` through `m030` and `m060`. Submit the two required files and, if desired, the script below. All files must be UTF-8 text, up to 8 MiB combined.

- `part.gltf` (required) — Embedded glTF 2.0 with base64 buffers. Keep external URIs, cameras and lights out of the file.
- `part.json` (required) — Use only `title`, `note`, `licence`, `tool` and `tool_version`, up to 8 KiB in total.
- `build.py` (optional) — Supply a Blender script that reproduces the model. Save it without the executable bit.

## Envelope and Mating Flanges
- Module-local glTF Y-up bounds: `X in [-12.2, +12.2] m`, `Y in [-2.2, +12.5] m`, `Z in [-7.2, +7.2] m`.
- Port and starboard mating flanges must reach `X <= -11.4 m` and `X >= +11.4 m` so adjacent berths connect seamlessly around the 360-degree orbital ring.
- Connect each new mesh island to the grounded structure within 5 mm. Keep at least 12% of the surface area off axis and use at least 100 distinct face normals.
- Starter berths need 3,000–18,000 triangles and at least four PBR materials. Standard berths need 6,500–35,000 and at least four. Showcase berths need 7,000–65,000 and at least five.
