# ROT.ATOMIC via hax: blocked

Run at repository root inside `nix develop` on x86_64-linux:

```bash
just verify::rotation-hax --keep
just verify::rotation-hax --audit --keep
python -B verification/tools/test_rotation_hax.py
```

Both Just commands **must currently exit nonzero**. Each emits one Evidence
record with status `extraction_failed`. The tests check reproducibility of
the gaps, not a proof. The audit command regenerates clean inputs only.
The full run also stages all four [shared mutants](../tools/rotation.py)
and a second clean extraction. All fail before semantic comparison. None
is a hax detection. `just verify::rotation` provides separate Rust examples.

## Extraction and integrity

Use the [same independent legacy-lean pin and trust boundary](README.md)
as authorization, not hax's Aeneas-based `lean` option. The [manifest](rotation/Cargo.toml)
points to the [shared driver](../rotation.rs). With `--keep`, inspect
`baseline/rotation.lean` under the emitted artifacts path. To repeat just
the translation inside `nix develop ./verification/hax`, run from
`baseline/verification/hax/rotation`:

```bash
cargo hax into -i '-** +rotation::rotation::update' legacy-lean
```

The [kernel](../../lib/did-prism/src/protocol/kernel/rotation.rs) mutates
slots borrowed from `keys.get_mut(id)`. The hax DirectAndMut phase reports
`HAX0003` on both pattern bindings and `HAX0010` on uses, including
`*slot = …` and `record.revoked = …`. See [upstream issue 420](https://github.com/pereq-dev/hax/issues/420).
Despite failure, hax emits a module. Lean with warnings as errors rejects
the `sorry` placeholders in both action branches and the unknown
`rust_primitives.hax.while_loop_return` in the early-return loop.
The command checks these diagnostics; it never imports this module.

A separate clean extraction under `validator/` selects just
`rotation::rotation::validate`. Lean accepts the
[validator theorem](../lean/Prism/Refinement/HaxValidation.lean), but
the [dependency audit](../lean/Audit/HaxValidation.lean) **rejects** it.
The axiom report lists `propext`, `Classical.choice` and `Quot.sound`.
The stricter transitive check finds opaque `String.Internal.append`
(via Lean arithmetic lemmas, indexed access and panic formatting).
This is not evidence of a Rust panic. Do not bypass the opacity check or
credit the validator, let alone the batch.

## Scope of the attempt

The validator statement quantifies over all hax slices (arrays shorter
than 2⁶⁴), copy dictionaries, key/time decoders and `usize` limits. It
requires an outer `RustM.ok` and inner success exactly when
`Prism.Rotation.valid .retained` holds. Vacancies disappear, revoked
records retain a timestamp, and issuing represents all non-master usages:
validation observes only master status, liveness and retained cardinality.
This quotient is insufficient for full post-state equality. The induction
uses the prefix's index, live-master flag and count. The count cannot
exceed the index, so both increments fit. It unfolds hax's own loop,
checked arithmetic and slice models, with no local library replacements.

The intended **unproved** step compares generated `update` against
[step](../lean/Prism/Spec/Rotation.lean) on arbitrary representable ordered
action slices, including empty decoded batches. Relate slots to unique
logical IDs via the adapter's injective interning, covering every retained
and referenced ID. Compare maps up to enumeration, including exact usage,
material, addition and revocation times, and compare heads. Require normal
termination, matching decisions in both directions and matching states:
install the entire successful result or retain the original on error.
For arbitrary finite histories, re-establish this relation after each
batch, allowing slot renumbering, and preserve unique IDs, live master
and retained limit from a valid initial state. There is no translated
step to start this induction. Input checks, interning, persistent map
conversion, installation and resolver behavior are outside this claim.

[ROT.LIMIT](../rules.toml) is a separate protocol disagreement. Replacing
the sole master among 50 live keys leaves 50 active (method permits) but
51 retained (V1 rejects). Even successful retained-limit refinement would
not establish method equivalence.
