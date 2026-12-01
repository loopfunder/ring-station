# Git-backed module addition test

The test submitted the creator seed `m002` as a new contribution. Its temporary
base lacked that file, so the Git gate saw a valid addition. The module checker
correctly rejected it because `docs/FORMAT.md` reserves the first three berths
even when empty. The suite had skipped this test before the project had a
`.git` directory.

The test now generates a valid submission from the `m004` work item with
`makeWitness`. It checks that the gate, module checker and final verdict accept
the addition with desk facts absent, present or malformed. In each case it also
checks that the gate rejects a mismatched PR title. Only the test fixture and
its expected berth changed.

`npm test` exited with status 0. All 183 tests passed, with 0 failures and
0 skips.
