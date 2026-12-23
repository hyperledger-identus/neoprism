# One key-only update with Aeneas

From the repository root on x86_64-linux in `nix develop`, with the
[verification prerequisites](../AGENTS.md):

```bash
mkdir -p target/verification
just verify::rotation-aeneas > target/verification/batch.json
just verify::rotation-aeneas --audit --evidence target/verification/batch.json
python -B verification/tools/test_rotation_aeneas.py
```

Both commands regenerate the production kernel via
[the translation root](../rotation.rs), compile the independent spec, and
check the actual Lean declarations in a disposable directory. Use `--keep`
to inspect the generated Rust translation and Lean modules. Each prints one
Evidence object. Nonzero means a gap. The audit can run without a saved
record; it does not authenticate a prior run or recheck its mutations.

## What the theorem says

[update_refines](../lean/Prism/Refinement/Rotation.lean) compares generated
`rotation.rotation.update` with
[Prism.Rotation.step](../lean/Prism/Spec/Rotation.lean) **under the retained
profile only**. The domain is all representable input slices with in-range
actions, not just valid rotations. No fixed action, slot, key or history
test bound is used. The theorem covers one batch; see the separate
[history proof](../HISTORY.md) for repeated calls under stable slot naming.

The input relation equates the head names and permits any permutation of
the decoded vector. Injective slot names distinguish logical IDs, not
positions in the association list. Vacancies disappear; revoked records
remain with key, usage, addition and revocation times. `uniqueIds` proves
uniqueness of these IDs. `focus` isolates a slot with a disjoint remainder
unchanged by writes. `apply_refines` covers each generated mutation and
the slice writeback. Induction on the remaining actions keeps the original
rollback state separate from the evolving candidate. A second induction
checks final validation, including that retained count never exceeds the
number of examined slots. Both inductions justify indexing and increments.

The **outer** generated result equals `.ok`, excluding modeled failure or
divergence. For **inner** `Err`, even after a valid prefix, there is no
state to install and the step rejects with the exact original state.
For `Ok`, the step accepts with the proposed head and a permutation of
all decoded result records. The actual head equals the proposed value,
vector length is unchanged and every unmentioned slot is exactly unchanged.
This proves agreement on both decisions, not particular error codes.

The claim starts after parsing, authorization, routing, previous-head
validation and ID interning. Faithful naming and projection of payloads,
usage, hashes and timestamps are adapter obligations. It assumes a single
slot for each ID including all mentioned IDs, even if initially absent.
It does not prove the Rust map conversion, service validation, conditional
installation, resolver continuation, mixed updates or preservation of
non-key processor fields. See [the catalogue](../rules.toml) for these
boundaries and ROT.LIMIT: replacing the sole master among 50 live keys
leaves 50 active but 51 retained; V1 rejects, the method profile accepts.

## Mutation and audit policy

Normal runs require audited clean proofs before and after the four shared
mutants. Each mutant must extract and compile. The corresponding
[executable probe](../lean/Prism/Examples/AeneasRotation.lean) must
observe the specific wrong Rust decision on the generated function, and
the general proof must fail. A compiler error alone is not detection.
These probes rely on Lean execution and are not imported by the proof.

The [auditor](../lean/Audit/RotationRefinement.lean) checks the generated
function's origin and the theorem types separately from the proof. It
permits only `propext`, `Quot.sound` and, for the update, `Classical.choice`.
The common opaque-dependency ban remains the default. This update and its
history lift use reviewed dependencies from pinned libraries: Lean platform word
size, string append in list panic diagnostics, `Lean.opaqueId` in arithmetic
proofs and Aeneas scalar wrappers for Usize max/width, U32 width and
UScalar max_def. Approval binds declaration and module, still traverses
dependencies, and permits no opaque protocol substitutes. The tools,
backend models and translation fidelity remain trusted.
