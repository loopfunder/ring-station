# Ring Station

Ring Station is a shared orbital habitat built one JSON module at a time. Its
60 berths are six-degree sectors with matching end flanges. Three founding modules and a showcase crane dock
anchor the station, and the first 30 contributor berths are specified in
`desk/items/`.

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
