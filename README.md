# Ring Station

Ring Station is a shared orbital habitat built one JSON module at a time. Its
60 berths are six-degree sectors with matching end flanges. Three founding modules and a showcase crane dock
anchor the station, and the first 30 contributor berths are specified in
`desk/items/`.

[**Designing a berth**](docs/CRAFT.md) shows how three modules make their functions visible from orbit.

## Take part

Choose an available berth on the Help Build desk. No GitHub account is needed
when the desk submits through its GitHub App. You can also open a pull request
that adds the one module file named in your item, for example
`modules/m004.json`. Use the item ID as the pull request title.

[Ring Station on Help Build](https://loopfunder.com/help-build/ring-station)

[The quality guide](docs/QUALITY.md) explains how the station measures craft and includes passing examples for all three tiers. [The format](docs/FORMAT.md) describes the coordinates and file layout. [The contribution
rules](CONTRIBUTING.md) describe the pull request template and credit.

```sh
npm run check -- modules/m004.json
```

A passing module prints `ACCEPTED:` followed by its berth and statistics.

**Your name on a Ring Station module**

The station cutaway shows your public handle beside the accepted module where visitors can see inside its berth. The credit stays with that module and appears on your contributor page.

## Look at it locally

Use Node 22 or newer. The site is static and uses a vendored renderer.

```sh
npm run registry -- --no-history
npm run serve
```

Open [the local viewer](http://localhost:8080/). Regenerate the ignored
`modules/index.json` after adding data. The Pages workflow generates the same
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

With a generated `modules/index.json`, run `node tools/preview-pages.mjs`.
It prints a loopback URL under `/ring-station/` and serves the public viewer
assets. The browser needs no development packages.

With an existing Playwright installation, headless Chromium and ffmpeg, run
`node tools/make-replay.mjs` to create `shots/ring-history.webm` and
`shots/ring-history.jpg`. The tool starts its own preview, scrubs the actual viewer
and closes the browser. Use `--published` to draw the currently published
Pages catalogue through the local viewer. The default uses the local catalogue.
Use `--playwright /path/to/index.mjs` and `--browser /path/to/executable`
when the tools are installed separately. `--single` supports a single-process
headless shell. `--out DIRECTORY` selects a different output directory.
Frames are captured at pixel ratio 2 so the module hulls stay legible on the
whole-ring view; `--scale 1` captures at the page's own size.

`node tools/make-renders.mjs` draws each installed module with the inspector's
own hull, materials and lighting and writes `thumbs/render/<id>.webp`, the lit
thumbnails in the module manifest and beside **Inspect**. It takes the same
`--playwright` and `--browser` options. A module installed after the last run
shows its hull and deck plan until the renders are refreshed.

For the optional browser checks, run
`python3 tools/verify-live-viewer.py PREVIEW_URL --browser /path/to/headless-shell`
with Python Playwright available. The checks use local activity, history and
presence fixtures. The contribution check and Node tests run independently
of the browser tools.

## Checks and licences

`npm test` runs the geometry, workflow, gate and viewer tests. The real Git
fixtures also run when the project is in a Git checkout and Git is installed.

On a pull request, the read-only `desk-check` job uses the base checkout to
enforce the one-file gate, berth-specific limits, flange geometry, clear
corridor and uniqueness against merged modules. A separate trusted service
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
- Load `desk/words.json` and the 30 work items in `desk/items/`. Berths m034–m059 need base work items before they can accept contributions. Berth m060 houses the showcase seed.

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
