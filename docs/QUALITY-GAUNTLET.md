# Rung 2/3 Visual Quality Gauntlet

Loopfunder's visual bar for flagship 3D worlds, PBR asset libraries, animated short films, and engineering libraries requires every new hero piece to pass a two-pass **Visual Quality Gauntlet** before merging:

1. **Baked PBR Surface Realism (Rung 2):** Flat single-color procedural primitives are no longer sufficient for Showcase or Standard hero assets. Embed UV-mapped PBR textures (`BaseColor`, `Roughness`, `Normal`, optional `KHR_materials_clearcoat`) inside `part.gltf` (up to 24 textures, zero external URIs, up to 8 MiB).
2. **Cinema-Grade Lookdev (Zero Pastel Washout):** Render a 4-view Cycles contact sheet (`studio_dramatic`, `golden_hour`, or `orbital_space` preset on the Modal NVIDIA L4 worker via `scripts/rung3-worker/modal_app.py`) under `AgX - High Contrast` / `Medium High Contrast` with 5:1 key-to-fill lighting or physical Nishita sky.
3. **Critique Pass (Render -> Look -> Fix):** Inspect all four angles (Hero 3/4, Opposite 3/4, Low Angle, Macro Close-Up) against the flagship gold standards (`blender-10k` `o0017`/`o0032`/`o0081`, `towers-blender` `p009`/`p011`, `ring-station` `m004`–`m007`). Fix any floating/misaligned parts, faceted curves, flat un-textured walls, or washed-out materials.
4. **Refine & Verify:** Re-render all four angles, verify visual craft >= 8.5/10 across Silhouette, Micro-Detail, Material Realism, and Lighting Readability, and confirm the local deterministic sandbox checker prints `ACCEPTED`.
