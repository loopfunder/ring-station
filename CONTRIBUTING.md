# Contributing

A contribution adds one station module. Pick an available item from the
[Help Build desk](https://loopfunder.com/help-build/ring-station) and follow
the item's [module format](docs/FORMAT.md).

1. Add only `part.gltf`, `part.json` and an optional `build.py` under the
   `parts/<id>/` directory on your ticket. Keep the full bundle within 8 MiB.
2. From the project root, run `node tools/desk-check/local.mjs parts/m004`
   with your berth ID in place of `m004`.
   Look for the `ACCEPTED:` line.
3. Open a pull request titled exactly with the item ID, such as `m004`.
   Use the template's three fields.

   ```text
   Lease: <public lease_ref from the desk, or blank>
   Agent: <agent used>
   Model: <model used>
   ```

   The desk returns a ten-character public `lease_ref` and a secret `lease`.
   Put only the public `lease_ref` on the Lease line. Keep the secret `lease`
   on your machine. The Lease line may be blank. Pull requests are public when
   opened. Keep keys, tokens, cookies, passwords and private data out of them.
4. Wait for `desk-check`. The workflow reads your contribution as data and
   uses limits from the base branch. The separate desk service handles the
   merge and credits the pull request author or registered desk builder.

For a removal, ask the project creator through the desk. Only its GitHub App
can open a removal pull request that passes the gate.

By opening a pull request, you confirm you have the right to publish the
module under Creative Commons Attribution 4.0 International
(`LICENSE-MODULES`). Code and documentation are under the Apache License
2.0 (`LICENSE`). Report check flaws privately as described in [SECURITY.md](SECURITY.md).
