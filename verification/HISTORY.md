# Key-only rotation histories

From the repository root on x86_64-linux in `nix develop`, with the
[verification prerequisites](AGENTS.md):

```bash
mkdir -p target/verification
just verify::history-spec > target/verification/model.json
just verify::history-spec --audit --evidence target/verification/model.json
just verify::history-aeneas > target/verification/kernel.json
just verify::history-aeneas --audit --evidence target/verification/kernel.json
python -B verification/tools/test_history.py
cargo test --locked -p identus-did-prism --all-features --test rotation
```

Each Just command checks fresh declarations and prints one `ROT.HISTORY`
Evidence object. Nonzero means a gap. Use `--keep` for the disposable Lean
modules. `--audit` rechecks from source; optional `--evidence` also requires
a matching proven record, not just a file or proof log. These commands
do not run or take credit for the [one-batch mutations](aeneas/ROTATION.md).
The separate Rust tests exercise published resolver examples, not proofs.

## Independent Lean result

[History](lean/Prism/Spec/History.lean) iterates the independent contextual
`step` in caller order. Each batch supplies actions, time and proposed head.
Assume a starting state with distinct retained IDs, at least one unrevoked
master, and the selected key count at or below the fixed limit. This is a
conditional invariant, not a proof of CreateDID or initialization.

[Theorems](lean/Prism/Theorems/History.lean) cover both the method (active)
and V1 (retained) policies, without a finite search cutoff:

- `step_preserves`: success installs the proposed head; failure returns the
  exact starting state. Either way the invariant holds. Each old record
  survives unchanged or receives its first revocation timestamp. No master
  or limit condition is required between actions.
- `history_preserves`: induction on arbitrary finite lists yields one decision
  per batch, the invariant and preservation of all earlier records. Apply
  this to any prefix, then restart there to cover IDs introduced later.
- `reserved_add_rejected`: after any history, even with arbitrary actions
  before and after the add, adding an old ID rejects the entire batch.

The [example](lean/Prism/Examples/History.lean) starts with one master and
limit two. A late conflict rejects a replacement. The same replacement
then succeeds, reuse of the revoked ID fails, and a further fresh rotation
succeeds only under active counting. The generated-kernel probe checks the
retained trace and final head, key records and timestamps. At the V1 limit
of 50, replacing the sole master among 50 live keys similarly gives 50
active but 51 retained; see [ROT.LIMIT](rules.toml).

## Production link and boundary

[history_refines](lean/Prism/Refinement/History.lean) uses the actual
[one-batch refinement](lean/Prism/Refinement/Rotation.lean) at every
induction step. `runKernel` invokes the freshly translated Rust update.
The **Lean harness** installs success, keeps the previous state on conflict
and continues. The proof excludes modeled outer failure or divergence and
equates the ordered accept/reject trace and final projected head and map
(up to permutation) with the **retained** model. The resulting model state
satisfies the invariant and record preservation. This is not an extraction
of the processor loop or a proof about the active profile in Rust.

Use a single injective slot naming and faithful key, usage, time and hash
projections for the whole history. The initial vector includes vacancies
for all absent IDs ever mentioned, including failed attempts. Any finite
input uses finitely many names; the vector and each action slice must fit
the generated representation. Vacancies decode to no records and do not
consume the retained limit. Every action is in range. Rejection keeps the
vector; on success the one-step theorem preserves its length. Thus bounds
and the map relation propagate without assuming later results. The proof
does not establish that a production adapter which re-interns or renumbers
IDs between calls implements this convention.

The boundary excludes parsing, authorization and signature verification,
hashing, routing, previous-head checks, adapter conversion, services and
mixed updates, installation by the processor, resolver continuation, ledger
ordering and resource exhaustion. A key-only history is not a proof about
all published operations.

The [model audit](lean/Audit/History.lean) checks exact theorem types,
links, transitive axioms and opaque dependencies independently of Rust.
The [lift audit](lean/Audit/HistoryRefinement.lean) additionally requires
the generated update in the runner and both the one-step refinement and
model induction in the proof. Both allow only `propext`, `Classical.choice`
and `Quot.sound`; only the lift uses the same reviewed runtime primitives
as the one-batch refinement. The Rust compiler, Charon/Aeneas translation
and backend remain trusted there. Example execution is not a proof input.
