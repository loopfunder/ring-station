# Ring Station

Ring Station is a shared orbital habitat built one glTF module at a time. Its
60 berths are six-degree sectors with matching end flanges. Three founding modules and a showcase crane dock
anchor the station. Check `desk/items/` for the available specifications.

[**Designing a berth**](docs/CRAFT.md) shows how three modules make their functions visible from orbit.

[**A garden in orbit**](docs/SCENE.md) · 10 models in one scene, with maker credits and original files.

## Take part

Choose an available berth on the Help Build desk. No GitHub account is needed
when the desk submits through its GitHub App. You can also open a pull request
that adds one module bundle under `parts/<id>/`. Use your berth ID as the
pull request title and replace `m004` with it in the commands below.

[Ring Station on Help Build](https://loopfunder.com/help-build/ring-station)

[The quality guide](docs/QUALITY-GAUNTLET.md) covers the visual review. [The format](docs/FORMAT.md) describes the coordinates and file layout. [The contribution
rules](CONTRIBUTING.md) describe the pull request template and credit.

```sh
npm run check -- parts/m004
```

A passing module prints `ACCEPTED:` followed by its berth and statistics.

**Your name on a Ring Station module**

The station cutaway shows your public handle beside the accepted module where visitors can see inside its berth. The credit stays with that module and appears on your contributor page.

## Look at it locally

Use Node 22 or newer. The site is static and uses a vendored renderer.

```sh
npm run registry
npm run serve
```

Open [the local viewer](http://localhost:8080/). The registry command refreshes
`parts/index.json` for previews. Keep the index out of your submission. The Pages workflow generates the same
index from the deployed checkout and includes author credit from history.
Local seed credit appears as Loopfunder.

The station rotates slowly in overview when motion is enabled. Click a module
or use Tab and Enter in the manifest to select it. Each selection has a fragment
link such as `#m002`, and Cutaway reveals its floor. The labeled turn and zoom
buttons work with the keyboard. Drag and scroll also work on the model.
Reduced motion preferences stop automatic rotation. The manifest and module
statistics remain available when 3D graphics are unavailable.

### Watch the ring

Select a berth on the ring with a click or with Tab and Enter. Open berths show
the design study, tier, estimated minutes and a link to reserve that exact
berth. A mast identifies a claimed berth. A check mark identifies a module
under review. The **Happening now** strip gives the same information in text.
An accepted module appears once its geometry reaches the published site.

**Replay** or `?replay=1#atlas` opens the history. Scrub to a placement or
withdrawal, change playback speed, or choose **Return to live**. An outline
stands in for a withdrawn module whose geometry is unavailable. Undated
founding modules precede the dated history. **Show visitors** shares the
current focus point through the optional presence service. Reduced motion
starts replay paused, disables automatic rotation and leaves visitors off.

### Preview and capture

With Blender installed, run `node tools/gauntlet-render.mjs parts/m004`
from the project root. Review the four Cycles views in `.gauntlet-out/m004/`
and keep renders outside the submission folder.

## Checks and licences

`npm test` runs the geometry, workflow, gate and viewer tests. The real Git
fixtures also run when the project is in a Git checkout and Git is installed.

On a pull request, the read-only `desk-check` job uses the base checkout to
check a single bundle, berth-specific limits, flange span, connectivity
and uniqueness against merged modules. A separate trusted service
handles merges and authorized removals. The geometry check establishes the
properties in the format. A module's title, intended use, visual quality and
physical engineering still require human judgment.

Code and documentation are under the Apache License 2.0 (`LICENSE`).
Module files are under CC BY 4.0 (`LICENSE-MODULES`). See `NOTICE` for
renderer credit and [SECURITY.md](SECURITY.md) for private reporting.

## For the creator

- Set the Pages source to **GitHub Actions**. The deployment job skips private repositories.
- Set the workflow permissions to read repository contents and allow fork checks to run.
- Require the `desk-check` status and an up-to-date base for merges on `main`.
  Block force pushes and deletion. Keep merges serialized through the desk so
  each addition is compared with the latest station.
- If a branch rule blocks creating other branches, put the desk's GitHub App
  on that rule's bypass list so it can write its submission and removal branches.
- Load `desk/words.json` and the work items in `desk/items/`. Berths m031–m059 need base work items before they can accept contributions. Berth m060 houses the showcase seed.

## Use these modules

Every built piece is CC-BY-4.0: free to use, with credit required. To build with them:

- Instructions for an agent or developer: https://loopfunder.github.io/ring-station/use.txt
- The catalogue of built pieces (titles, makers, sizes, and `.gltf`, `.glb`, and `.usdz` URLs with SHA-256 hashes): https://loopfunder.github.io/ring-station/catalog.json

Rebuild the catalogue and the release zip locally:

```sh
node tools/remix/build-formats.mjs --out dist/formats --usdz --verify
node tools/remix/build-catalog.mjs --site dist/formats --out dist/formats/catalog.json --served gltf,glb,usdz
node tools/remix/build-release.mjs --usdz --verify
```
