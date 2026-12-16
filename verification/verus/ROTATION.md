# Verus: key-only V1 rotation

Inside the repository's `nix develop` on x86_64-linux:

```bash
mkdir -p target/verification
just verify::rotation-verus >target/verification/rotation-verus.json
just verify::rotation-verus --audit --evidence target/verification/rotation-verus.json
python -B verification/tools/test_rotation_verus.py
```

The first command after setup runs clean, four isolated mutants and clean
again. Each stage runs the unannotated Rust cases before Verus. Detection
requires the named Rust disagreement **and** a Verus failure in the intended
function: the live-master scan invariant for `missing-final-master`, the
`apply` postcondition for `reuse-id` or the `update` postcondition for
`partial-commit` and `reject-rotation`. Compilation errors do not qualify.
The shared reuse mutant borrows the matched slot immutably because Verus
rejects an implicit mutable binding in a match guard.

Audit regenerates the clean proof. With `--evidence` it also rejects stale
or unproven records; it does not recheck historical mutation logs.
Use `--keep` to inspect staged sources and raw `verus.json` solver statistics
under the reported artifacts directory. Each command emits one evidence
record; require exit zero and `proven`. Wall seconds exclude Nix startup.

## What is proved

[Annotations](../tools/annotate_rotation.py) insert attributes, return
names, ghost code and [contracts](rotation.vrs) into a disposable copy of
the [production kernel](../../lib/did-prism/src/protocol/kernel/rotation.rs).
The executable statements remain in place. The three functions have no
input preconditions. Both loops have decreasing remaining lengths; bounds
on indices and counters exclude modeled indexing and overflow failures.

The mapping to [the rules](../rules.toml) and
[Lean](../lean/Prism/Spec/Rotation.lean) is manual, **not** a proof between
the two languages:

- ROT.ID / ROT.ORDER: a slot is one logical ID. Ignore vacancies and map
  each occupied slot to a record with the same payload, master flag
  (usage is master), addition time and optional revocation time.
  `change` specifies one action by functional update, framing every
  other slot. Unlike a vacancy, a revoked record still reserves its ID.
  Out-of-range slots reject. `prefix` folds in order; `failed_prefix`
  proves no suffix can rescue failure. The action loop tracks the exact
  successful prefix and proposed head, **not** a live master or key limit.
- ROT.FINAL / ROT.LIMIT: `validate` scans the final slots. The scan tracks
  the retained count and whether the portion scanned contains a live
  master. `replacement` proves that removing a live master (even the last)
  then adding a fresh master succeeds exactly when one more retained
  record fits, with both timestamps and resulting head specified.
  V1 disagrees with the method: starting with 50 live keys, this replacement
  leaves 50 active but 51 retained. Rust rejects; the method allows it.
- ROT.ATOMIC: `update` agrees with `step` on both decisions and complete
  post-state, including empty decoded batches. `observe` decodes success
  as installation of the returned candidate and rejection as keeping
  the old snapshot. Rollback is at this by-value boundary, not proof
  of actual installation or persistence. Error payloads are not compared.
- `history_preserves` inducts over arbitrary finite prefixes of `step`
  from a valid initial snapshot with a fixed limit. Rejections count as
  steps. Every prefix preserves a live master, the retained limit and
  existing associations; only a live record can acquire a revocation.
  The theorem quantifies over slot sequences, with stable names within
  a history. Absent IDs can be padded with vacancies. Correspondence to
  the adapter's fresh interning between batches is **not** proved.

## Trust and repair

No ROT.INPUT proof: routing, parsing, previous head, authorization, hashes,
ID interning, key conversion, mixed batches, services, unrelated processor
state, initialization and resolver replay are outside this target.
Trust the [pinned toolchain](flake.nix) (Rust stable, not production
nightly), Verus and its translations, Z3 and vstd external models, including
Vec views and slice coercions, indexing, mutable borrows via `get_mut`,
Option, Result and `?`. Assume library operations and drops terminate
normally and resources suffice. No local external bodies or admissions.

The runner requires whole-crate `--no-cheating` and actual SMT queries
for the named executable and proof functions. After a change inspect
the staged module linkage, anchors, preconditions, rule mapping and proof
statements before refreshing `REVIEWED` with `fingerprint(REVIEW_INPUTS)`
in [rotation_verus.py](../tools/rotation_verus.py). The digest guards
against accidental weakening, not malicious changes to the checker.
Never repair a failure by editing generated output.
