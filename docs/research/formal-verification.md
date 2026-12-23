# Formal verification of NeoPRISM V1

**Historical research, not current guidance.** The [implemented experiment](../../verification/README.md)
covers authorization and master key rotation instead of the pilot proposed
below. See the [original plan](../../verification/PLAN.md) for that change
of scope and the [final evaluation](../../verification/EVALUATION.md) for
the recommendation and limitations. No verifier was adopted by this work.

The original proposal was to start with **storage-chain isolation and DID deactivation**. They cross the
SSI/VDR boundary that NeoPRISM would still own under [proposed ADR 0001](../src/architecture/decisions/0001-adopt-sdk-rust-prism-method-kernel.md).
Use Kani for a small executable check, then try Aeneas and Lean on the same
production function if arbitrary histories and independent proof checking
are priorities. Choose Verus instead if maintaining proofs in Rust matters
more. Do not maintain three permanent proof stacks.

## What to specify

These are candidate obligations from the implementation at the time, not a
conformance verdict. Before freezing them, pin the [PRISM method spec](https://github.com/input-output-hk/prism-did-method-spec)
and applicable VDR profile to revisions, map each rule to a clause and a
[conformance case](../src/prism-test/README.md), and record intentional
compatibility differences. Specify acceptance **and** rejection: a reducer
that rejects everything would satisfy most safety properties below.

### First priority: authority and state transitions

- **Authorization.** [Published initialization and processing](../../lib/did-prism/src/protocol/mod.rs)
  check creation against the candidate keys, later operations against the
  pre-state. [V1 signature checks](../../lib/did-prism/src/protocol/v1.rs)
  require a live master for SSI and a live VDR key for storage, with a valid
  signature for that key and message. A newly added key cannot authorize its
  own addition. Unpublished long-form initialization is a separate case.
- **Atomic updates.** Apply actions in order to a candidate. If any action or
  final check fails, preserve the entire prior state and processor, including
  heads and revocation records; diagnostics may change. Prove that a valid
  rotation can remove the last master and add a fresh one in one batch, but
  cannot commit without a live master. [Creation parsing](../../lib/did-prism/src/did/operation/ssi.rs)
  establishes the base case; `UpdateDidValidator` checks the final candidate.
- **Independent histories.** SSI update/deactivate must reference the current
  DID head. VDR update/deactivate must reference the current head of a live
  entry, not just its initial hash. A successful VDR operation changes only
  that entry (or creates one), never the DID head. Ordinary SSI updates
  preserve storage. DID deactivation is the explicit exception.
- **Terminal deactivation.** Prove all live keys, services and entries are
  revoked, none appear in the [finalized active maps](../../lib/did-prism/src/protocol/mod.rs),
  and no later operation in that published history can restore authority.
  Prove this from the absence of live signers, not an invented status flag.

### Second priority: assumptions that need their own checks

- **Target identity.** The SSI parser reads the target ID, but V1 update and
  deactivate visibly check the previous hash without comparing that ID to
  `state.did`. Establish where histories are partitioned by DID, or require
  an explicit equality check. Test mixed-DID histories before claiming
  isolation. A proof assuming correct routing does not prove routing.
- **Revocation and limits.** Key and service IDs remain reserved within
  their respective maps. V1 counts retained records, including revoked ones,
  toward [limits of 50 each](../../lib/did-prism/src/did/operation/mod.rs).
  Confirm lifetime versus active counts against the chosen profile.
- **Wire identity.** [Hash helpers](../../lib/did-prism/src/lib.rs) hash the
  re-encoded inner operation for chaining and the signed envelope for the
  operation ID. V1 verifies re-encoded inner bytes. Do not assume re-encoding
  preserves original wire bytes; ADR 0001 describes the distinction. Test
  unknown and duplicate fields separately from the reducer proof.
- **Replay.** [Published resolution](../../lib/did-prism/src/protocol/resolver.rs)
  sorts by metadata, starts at the first valid create, then folds the rest.
  Prove equal results for the same ordered input. Permutation independence
  needs a tie policy or unique positions. V1 version updates currently
  return the same processor; this is not a proof of upgrade semantics.

## Pilot: prove the storage lookup and commit rule

[Storage mutation](../../lib/did-prism/src/protocol/mod.rs) searches by
current hash with `find_map`; [DID deactivation](../../lib/did-prism/src/protocol/v1.rs)
assigns the same terminal hash to multiple revoked entries. Thus **all heads
are unique** is the wrong invariant. Require that each live head identifies
exactly one record across the entire map. Revoked heads may coincide with
one another. Prove preservation under explicit hash freshness conditions,
including why a replay cannot reintroduce a head; collision resistance alone
says nothing about repeated identical bytes.

1. Define a reference relation over entries keyed by initial hash. For a
   well-formed, authorized update with a fresh next hash, accept iff a live
   record matches the predecessor. On success preserve its initial ID, set
   its new head and data, and preserve every other record and the DID head.
   On rejection preserve all state. Treat verification as a predicate of
   key, bytes and signature, not an unconstrained global success flag.
2. Isolate the actual Rust selection/update logic behind a small function
   used by production. Start with three symbolic entries, small symbolic
   hash labels, arbitrary revocation flags and two successive operations.
   Cover success, stale predecessor, revoked target and two live entries
   followed by DID deactivation. Check that each case is reachable. Remove
   the revoked check locally and require a counterexample. If using an array
   instead of `im_rc::HashMap`, report the adapter as unproved.
3. For Lean, extract that function, keep generated definitions separate from
   handwritten proofs, and define `abs` from concrete records to the reference
   map. Prove the following schema, including no panic and termination:

   ```text
   Inv(s) ∧ Env(s, op) ∧ runRust(s, op) = (status, t)
     → Spec(abs(s), op) = (status, abs(t)) ∧ Inv(t)
   ```

   Separately prove that `runRust` always returns a result on this domain.
   `Env` states environmental assumptions, not successful validation. Prove
   initialization, then induct over ordered operations, including rejected
   steps. Only claim arbitrary histories once every relevant step is covered.
4. Pin Rust, extractor, prover and solver versions in a separate Nix check.
   Regenerate from production, fail on extraction errors, review opaque
   dependencies and Lean `#print axioms`, and disallow `sorry`. Record bounds,
   assumptions, proof time and code changes. Keep conformance and replay tests
   for protobuf, crypto, persistence and indexing outside the proof.

## Tool comparison

**Source caveat:** `nix develop` timed out fetching dependencies before the
source requests ran. The links below point to official project materials, but
this comparison is provisional. Check current feature support and maturity
against the versions under consideration.

Checking every trace up to a fixed length differs from proving an invariant
for arbitrary finite traces. The latter requires proving that initialization
establishes the invariant and every allowed transition preserves it. A proof
about a separate model also needs a link to the executable transition.

### Kani: check executable Rust

Write a `#[kani::proof]` harness, generate symbolic inputs with `kani::any`,
constrain them with `kani::assume`, and run `cargo kani`. A bounded sequence
can expose a failing trace. Alternatively, check preservation from an arbitrary
invariant-satisfying state and verify initialization separately. This avoids a
trace-length bound, but each harness must still cover the intended state space
and pass loop unwinding checks. Trust includes the Rust translation, CBMC,
and any stubs or assumptions. Kani has a documented Cargo workflow and
counterexample playback; large bounds can make checks expensive.
[Kani book](https://model-checking.github.io/kani/) ·
[Project and releases](https://github.com/model-checking/kani)

### Verus: prove transitions alongside Rust

Use `state_machine!` to describe initialization and transition rules, then
supply inductiveness proofs. Specify how executable Rust implements those
rules using contracts and proof code. Verus uses Z3; trust includes Verus's
encoding, the solver, and specifications accepted without checking bodies.
Dedicated state-machine support distinguishes this research tool, but it
verifies a subset of Rust.
[State-machine guide](https://verus-lang.github.io/verus/state_machines/) ·
[Verus project](https://github.com/verus-lang/verus)

### Creusot: prove Rust contracts

Express the invariant in Pearlite, require it before a transition, and ensure
it afterward. Add loop invariants and lemmas as needed. Creusot generates
proof obligations for Why3 and automated provers. Trust includes the
translation, prover results, and contracts for external code. The project
provides a Cargo workflow and standard-library specifications; check coverage
for the exact APIs used. This is a contract-based workflow rather than a
state-machine DSL.
[Creusot guide](https://creusot.rs/guide/) ·
[Creusot project](https://github.com/creusot-rs/creusot)

### Aeneas and hax: prove translated programs in Lean

- **[Charon](https://github.com/AeneasVerif/charon) and
  [Aeneas](https://github.com/AeneasVerif/aeneas):** Charon extracts Rust
  compiler IR into LLBC. Aeneas translates supported code into functional
  definitions, handling mutable borrows through backward functions. Generate
  Lean definitions and prove preservation over them. The project provides
  Lean examples and proof automation; borrow patterns and unsupported Rust
  constructs can constrain extraction.
- **[hax](https://github.com/hacspec/hax):** Use the Cargo frontend and Lean
  backend to translate selected Rust items, then prove transition properties
  in Lean. Treat Lean support as evolving: confirm backend-specific examples,
  library models, and supported constructs rather than assuming parity with
  other hax backends.

For both, the [Lean kernel](https://lean-lang.org/doc/reference/latest/)
checks proofs about generated definitions, not their equivalence to Rust.
Trust still extends to extraction, translation, external models, and any
axioms or admitted proofs. Regenerate definitions and recheck proofs after
Rust changes.
