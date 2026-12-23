# Bounded key-only rotation (Kani)

From the repository root inside `nix develop` on x86_64-linux:

```bash
mkdir -p target/verification
just verify::rotation-kani --keep >target/verification/rotation-kani.json
just verify::audit-rotation-kani --evidence target/verification/rotation-kani.json
python -B verification/tools/test_rotation_kani.py
```

Each Just command writes one `ROT.ATOMIC` Evidence object to stdout.
`bounded` is success, **not** a theorem. A nonzero exit is a gap; failure
before entering the shell produces no record. Wall time excludes shell
startup. `--keep` is optional; do not commit generated files. See
[the rule catalogue](../rules.toml) and [independent Lean
spec](../lean/Prism/Spec/Rotation.lean). `just verify::rotation-spec` and
`just verify::rotation` run separate examples, not dependencies of Kani.

## Correspondence and limits

[The driver](rotation.rs) imports [the shared root](../rotation.rs), not a
model of the production algorithm. `ordered_batch` checks **one** call of
`protocol::rotation::update` for every valid four-slot input, including
vacancies, revoked records and multiple masters. Stable slot indices stand
for unique logical IDs. No malformed indices. Each slot can independently
be vacant or contain a record with a Boolean master flag, `u8` material,
`u8` addition time and optional `u8` revocation time. Old and proposed heads
and batch time are independent `u8` values. Actions are all ordered words
of length 0–3 over those IDs, with arbitrary `u8` key and Boolean master
for adds. This includes empty decoded batches; not a raw input policy.

The precondition is exactly a live master and at most the selected number
of retained records: V1's 50 or a scaled limit 1–4 to exercise overflow
in the small universe. The oracle uses a manual characterization of
`Prism.Rotation.step .retained`. Projecting onto each ID, an empty trace is
always allowed; the only legal nonempty sequences are remove for a live ID,
and add or add-then-remove for a vacant ID. A revoked ID permits neither.
Actions on distinct IDs affect disjoint slots. Check both decision directions,
head, length, all records and times (including untouched slots), and the live
master and retained-size invariant of the observed state. Interpret `Err` as
unchanged input: the owned candidate is not returned. **Installation only on
success is an adapter obligation**, not proven rollback of processor writes.
A required cover reaches removal of the sole master before replacement;
another reaches a failing third action after a valid replacement prefix.

`retained_boundary` is a separate **family**, not arbitrary 51-slot states:
49 or 50 live records including one master, fixed existing payloads, remove
that master and add a fresh one with symbolic payload, time and proposed
head. Cover the two input sizes independently of the assertion. Require
the complete successful result at 50 retained, and
`TooMany(51)` at 51. In the latter case **ROT.LIMIT disagrees**: the method
allows 50 active keys but V1 counts the revoked record too. This is not
method refinement and not a Kani failure.

History bound one. No induction, initialization, signature or parsing,
ID interning, real hashes or time, mixed batches, service validation,
map conversion, processor, storage or resolver proof. Allocation assumed
successful. No stubs, harness assumptions or disabled checks. Unwind 5 for
four slots and 52 for the 51-slot family, with unwinding assertions on.
Kani can fully expand constant loops without emitting separate assertions.
Require every emitted unwind and safety property to succeed. Only three
specific library arithmetic assertions may have `Unreachable` status
(allocation size, pointer alignment, formatting); never the claim, a
production check or a cover. Unsupported-construct guards must also succeed.
Trust the pinned Kani shell (including its Rust nightly, not production's),
compiler, Kani models and translation, CBMC, CaDiCaL and the reviewed manual
correspondence; this is not a machine-checked Rust–Lean link.

## Reproduction

`audit-rotation-kani` regenerates fresh clean checks. The optional saved
record must match the current rule, target, versions, identity, bounds,
assumptions and domain and be `bounded`. This does not authenticate saved
logs or replay historical mutations; required detections and clean reruns
must be recorded. Review the driver, assumptions,
claims, production imports, witness mapping and backend flags before
changing [the audit pin](../tools/audit_rotation_kani.py): native JSON
reports assertion labels but not terms. The production file is fingerprinted
and rechecked, not pinned to an old implementation.

A clean run checks the two searches and four focused decisions. The campaign
then stages each shared mutation separately, runs its focused harness and
requires a replay of the named assertion failure. Finally it reruns the
clean suite. Focused cases use symbolic payloads and times. Controls include
fresh versus reused ID, present versus missing final removal and both orders
of replacement. Mutation detection is not credited to the broader searches.

| Mutation | Harness | Required counterexample |
| --- | --- | --- |
| `missing-final-master` | `non_master_replacement` | non-master replacement accepted |
| `reuse-id` | `reserved_id` | outgoing ID reused |
| `partial-commit` | `late_failure` | remove absent ID 3 after replacing master accepted |
| `reject-rotation` | `replace_last_master` | remove-first replacement rejected |

Inspect `kani.log` and `results.json` per harness in the retained directory.
Each mutation diagnostic also contains the generated native test and output.
Kani can deduplicate a failing input against a cover. If the assertion has
no separate test, the runner tries the cover inputs and still requires
the exact assertion panic in native playback.
For example, expect one failing test, `ROT.ATOMIC replacement mismatch`
and exit 1:

```bash
work=$(jq -r .artifacts target/verification/rotation-kani.json)/partial-commit
nix develop --ignore-environment --keep HOME ./verification/kani --command \
  bash -c 'cd "$1" && kani-driver playback -Z concrete-playback verification/kani/replay.rs -- kani_concrete_playback_late_failure_' _ "$work"
```
