# Ring Station Rung 1 Module Format

Each orbital berth under `parts/m001/` through `parts/m060/` is an up to 3-file UTF-8 bundle (`<= 8 MiB` total):
- `part.gltf` — Embedded glTF 2.0 (base64 buffers, zero external URIs, zero lights or cameras)
- `part.json` — Metadata (`title`, `note`, `licence`, `tool`, `tool_version`)
- `build.py` — Optional procedural Blender Python script reproducing `part.gltf` (`--out <path>`, non-executable UTF-8)

## Envelope and Mating Flanges
- Module-local glTF Y-up bounds: `X in [-12.2, +12.2] m`, `Y in [-2.2, +12.5] m`, `Z in [-7.2, +7.2] m`.
- Port and starboard mating flanges must reach `X <= -11.4 m` and `X >= +11.4 m` so adjacent berths connect seamlessly around the 360-degree orbital ring.
- Quality floor modeled on `m060` Terminator Crane Dock: PBR metallic/roughness materials (`>= 4` materials), curved/bevelled geometry (`>= 12%` off-axis surface area, `>= 100` distinct normals), and `3,000–65,000` triangles by tier.
