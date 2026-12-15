# Verification feasibility: recommendation for review (#414)

**Proposal, not adoption.** If maintainers can own the proof and toolchain
updates, prefer independent Lean plus Aeneas for the two existing kernels.
Use Kani selectively when a replayable failing input would help. Keep Rust
regressions either way. Do not require CI, carry four parallel proof stacks
as policy, or expand the scope on this evidence. With no reviewer for the
translation boundary and proof repairs, prefer no verifier adoption.

## What drives the choice

1. **Correctness of production code.** Aeneas connects both translated
   kernels to the same executable Lean definitions, including rejection.
   It can also lift the actual generated update to arbitrary finite
   [key-only histories](HISTORY.md). Verus is a credible alternative if
   maintainers prefer Rust contracts and accept reviewing a second statement
   of the rules by hand. Neither Lean nor an SMT solver checks that a Rust
   compiler or translator preserved the original source semantics.
2. **Finding defects.** Compare the same wrong decisions, not tool exits.
   The [authorization mutations](tools/authorization.py) cover revoked
   signers, both crossed roles and refusing a valid master. The
   [rotation mutations](tools/rotation.py) cover losing the last master,
   reusing an ID, committing a failed prefix and rejecting a valid
   replacement. Rust examples already target these mistakes. Detection
   alone does not distinguish proof from testing or show the rate of
   finding new defects. Kani adds symbolic search and native playback;
   rotation mutant witnesses come from focused harnesses, not a claim
   that general search found them unaided.
3. **Protocol properties.** Independent Lean separates the active-key
   method rule from retained-record V1 compatibility. Replacing the sole
   master among 50 live keys leaves 50 active but 51 retained: the method
   permits it, V1 rejects. This [ROT.LIMIT disagreement](rules.toml)
   needs separate protocol review, not a proof repair. The model proves
   preservation from a valid initial state for either policy. No Rust
   result here establishes active-policy equivalence or initialization.

### Production and trust boundaries

All four paths share the ordinary Rust kernels, not four implementations.
[V1](../lib/did-prism/src/protocol/v1.rs) passes a selected optional signer,
typed operation and verification callback to `authorize`. Classifying seven
kinds, checking liveness and purpose, and requiring verification of the
selected triple do not prove lookup, candidate versus pre-state selection,
protobuf conversion, re-encoding or cryptography. Assume a total verifier.

Rotation was more invasive: the [adapter](../lib/did-prism/src/protocol/v1/rotation_adapter.rs)
interns IDs, including absent and revoked ones, projects a candidate vector
and reconstructs the map. `update` processes ordered key-only actions,
checks the final master and retained count, and returns the whole candidate
with its new head or an error. Rejection means no result to install. The
history harness keeps the pre-state and uses stable, padded slots. Neither
that convention nor the Rust contracts prove actual re-interning, processor
commit, parsing, routing, previous-head checks, service validation, mixed
batches, resolver continuation or ledger order. Review these adapters even
when every kernel proof passes. No backend needs a release dependency.

### Tool trade-offs

- **[Aeneas](aeneas/ROTATION.md):** Charon, a matching nightly, Lean and a
  separate Lake/mathlib cache. Handles the generic callback, mutable slots,
  loops and early errors here. The price is explicit decoding, borrow and
  loop reasoning, and review of backend models and opaque library primitives.
  Lean goals identify cases; generated rotation probes distinguish a wrong
  decision from tactics merely breaking.
- **[hax](hax/README.md):** independent THIR `legacy-lean` needs a separate
  compiler, Lean library and trusted identifier-printer patch. It can
  refine authorization against the same Lean spec. The default Lean
  route delegates to Aeneas. Defer this alternative while mutable
  `get_mut` bindings and early loop returns block [rotation](hax/ROTATION.md).
  `HAX0003`/`HAX0010` and incomplete output are extraction failures, not
  counterexamples. A final validator proof is not a batch proof.
- **[Verus](verus/ROTATION.md):** packaged stable Rust, vstd and Z3;
  supports these borrows, `?` and loops with staged contracts, invariants
  and ghost code. Fast feedback on a failed postcondition or invariant,
  but inspect the unannotated witness too. Trust external models and the
  manual correspondence to Lean. Maintain insertion anchors and review
  pins. History induction is over the contract's step, not a Lean lift.
- **[Kani](kani/ROTATION.md):** packaged nightly, models, CBMC and solver;
  no extraction to Lean, but a manually mapped assertion. Authorization
  uses Boolean payloads and all predicate tables on those triples. Rotation
  checks one batch, four slots and up to three actions, plus a separate
  49/50-key replacement family. Inspect covers, unwind checks and native
  replays for concrete diagnostics, not induction.

The small authorization proofs are a poor guide to maintenance cost.
For rotation, both the Aeneas refinement and the Verus proof and
annotation files exceed the size of the kernel itself. Even the bounded
Kani harness does. The extra reasoning about mutable state is worth
maintaining only if reviewers can also check the unproved adapter.

## Reproduce the comparison

Use a clean checkout on an otherwise idle x86_64-linux host. Enter
`nix develop` at the root; run the blocks **inside** that shell. Allow
network access for the first [dependency setup](AGENTS.md). Keep the same
host and revision, run sequentially, and record load and any contention.
The pinned tool shells use different Rust compilers from production.

```bash
git rev-parse HEAD
git status --short
uname -a; lscpu; free -h; uptime
mkdir -p target
just verify::all --json >target/campaigns.json
just verify::report
just verify::audit-all --measure --json --only \
  authorization-aeneas authorization-hax authorization-verus authorization-kani \
  rotation-aeneas rotation-hax rotation-verus rotation-kani >target/rechecks.json
just verify::report-json >target/comparison.json
uptime
```

Expect each full selection above to exit nonzero while rotation-hax is
blocked. Do not stop at the first failure. Check that **only** that row
has a gap, with `extraction_failed` on both check and audit. Check the
[report](REPORTING.md) for current scope, bounds, assumptions, versions
and matching source/spec fingerprints across the four tools per slice.
An audit alone cannot establish coverage. Compare mutation IDs,
diagnostics and clean reruns; never credit an extraction or compilation
error.

```bash
jq '.rows[] | {name,status,scope,lines,versions:.check.versions,
  mutations:[.check.mutations[] | {id,outcome,clean_rerun}]}' target/comparison.json
jq -r '.rows[] | .audit.measurements as $m | [.name,.status,
  $m.wall_seconds,$m.incremental_wall_seconds,
  $m.max_child_rss_kib,$m.incremental_max_child_rss_kib] | @tsv' target/rechecks.json
```

Use the first pass to warm dependencies and check mutants, **not** for
speed comparisons. The timed pair is clean output regeneration and an
immediate unchanged repeat, both including backend setup and integrity
checks but excluding Nix startup. There is no incremental proof reuse.
These are single samples of different obligations, not cold installs,
cache hits or a ranking of equivalent proofs. Failed hax work includes
validator checking. RSS is maximum individual child KiB, not concurrent
peak memory; Kani runs searches in parallel. Count physical lines by path
including comments, not generated output. Shared specs overlap. Compare
proof files (including Verus insertion code for rotation) separately from
harnesses, adapters, packaging and audit machinery.

## Repeat the isolated repair exercise

After timing, create a disposable checkout. Keep its evidence separate.

```bash
scratch=$(mktemp -d)
git worktree add --detach "$scratch/repair" HEAD
cd "$scratch/repair"
mkdir -p target
just verify::authorization >target/before.json
# Warm the separate Lake cache unless dependencies are already present.
just verify::audit --rule AUTH.SIGNED >target/baseline-audit.json
```

In [authorization.rs](../lib/did-prism/src/protocol/kernel/authorization.rs),
move only the `match kind { ... }` expression, arms unchanged, into a private
`fn classify_operation(kind: Kind) -> OperationClass` after `authorize`.
Replace the assignment with `let class = classify_operation(kind);`.
The pure match still runs once at the same point. Do not change a signature,
error path, mutation, spec, premise or expected theorem.

```bash
tools=(authorization-aeneas authorization-hax authorization-verus authorization-kani)
just verify::all --json --only authorization authorization-spec >target/controls.json
just verify::audit-all --json --only "${tools[@]}" >target/red.json
jq '.rows[] | [.name,.audit.status,.audit.diagnostics[-1]]' target/red.json
```

Require passing Rust and independent Lean controls. Record audit failures
before repair; read `.audit.status`, not the still-missing campaigns.
Measure elapsed time, iterations and changed lines separately from backend
run time. The repair to try on the experiment pins (paths relative to
`verification/`):

- In `lean/Prism/Refinement/{Authorization,HaxAuthorization}.lean` add
  `authorization.classify_operation` next to `kernel.is_eligible` in the
  main `simp` list. Both generated calls otherwise remain in the goal.
- Verus reports an ignored helper. **Do not assume its contract.** Add
  `verus/classify.attr` following `eligible.attr`: no precondition, ensure
  the result is `NonStorage` for the four method kinds and `Storage` for
  the other three. In `tools/verus.py` include it in `ANNOTATIONS`, insert
  it at `fn classify_operation` in `auth.DECISION`, and require the
  `authorization::authorization::classify_operation` query in `OBLIGATIONS`.
  Review the new contract against `Prism.classify`, witnesses and staging
  before updating `REVIEWED` to `fingerprint(REVIEW_INPUTS)`. From the root:
  `PYTHONPATH=verification/tools python3 -B -c 'import verus; print(verus.fingerprint(verus.REVIEW_INPUTS))'`.
- Leave Kani unchanged. Never patch generated output or bypass an audit.

```bash
just verify::all --json --only "${tools[@]}" >target/green.json
jq '.rows[] | [.name,.status,.check.measurements,.audit.measurements,
  [.check.mutations[] | {id,outcome,clean_rerun}]]' target/green.json
git add -N verification/verus/classify.attr
git diff --numstat
```

Require fresh successful campaigns and audits, with all four detections
and clean reruns per tool. Compare with the original claims. This exercise
tests a helper extraction, not state representation changes or tool upgrades.
Keep review notes outside Git. After inspecting the scratch changes, return
with `cd -`, remove only that disposable tree with
`git worktree remove --force "$scratch/repair"` and `rmdir "$scratch"`.
Never commit reports, benchmarks or generated definitions.
