# NeoPRISM formal verification experiment

Can we prove that the Rust used by [V1](../lib/did-prism/src/protocol/v1.rs)
makes the right decisions, and keep those proofs working as the code evolves?
This experiment implements two slices: **authorization** and **master key
rotation**. The first isolates a decision. The second tests whether the same
approach works for ordered changes to mutable state, including rollback.

The [evaluation](EVALUATION.md) recommends Lean with Aeneas for these two
kernels only if maintainers can review translations and repair proofs.
This is not a decision to adopt a verifier, require CI or change the protocol.
The kernels are ordinary Rust in NeoPRISM. Normal builds need no verifier
and the experiment requires no SDK-Rust changes.

## Run the experiment

Enter `nix develop` at the repository root on x86_64-linux. See the
[setup notes](AGENTS.md) for pinned environments and first-run network
requirements. Start with the independent authorization theorem and its
Aeneas proof against translated Rust:

```bash
just verify::all --only authorization-spec authorization-aeneas
just verify::report --only authorization-spec authorization-aeneas
```

For the full comparison, run these commands separately:

```bash
just verify::all
just verify::report
just verify::report-json
```

**Expect a nonzero exit from the full run and both full reports.** The
[independent hax backend](hax/ROTATION.md) cannot translate the mutable
slot bindings and early returns in the rotation loop. Look for
`extraction_failed` on the `rotation-hax` check and audit. Its separate
final-validator theorem covers neither the batch nor its mutations.
Investigate any other gaps. Do not use `&&` to chain reports to a run.

Reports read local evidence without rerunning checks. See
[reporting](REPORTING.md) for selection, cache freshness, measurements
and exit codes, and the [Just recipes](../tools/just-recipes/verify.just)
for individual commands. Standalone recipes such as `just verify::spec`
(eligibility only) emit their own evidence, not suite cache entries.

## What counts as correctness?

The priority is to establish implementation correctness, then find defects,
then study the protocol itself. Rejecting every operation would satisfy many
safety properties. We therefore require agreement on **both acceptance and
rejection**, not just preservation of invariants on success.

The [rule catalogue](rules.toml) pins clauses of the PRISM method and draft
VDR profile and records interpretations, assumptions and production symbols.
Rust behavior and [conformance scenarios](../docs/src/prism-test/README.md)
are evidence, not normative definitions. Keep three questions separate:

1. What should happen? The [executable Lean specification](lean/Prism/Spec/)
   uses mathematical values and lists, independent of extracted Rust types.
2. Which properties follow from those rules? The [protocol theorems](lean/Prism/Theorems/)
   reason about the model alone.
3. Does the implementation agree? The [refinement proofs](lean/Prism/Refinement/)
   relate translated production functions to the model. A proof about a
   handwritten copy would not make that connection.

For a state transition, let `abs` project the concrete state and `decode`
interpret a typed input. The intended claim under the named assumptions is:

```text
For every related state s and representable input op:
    runRust(s, op) terminates with result r without modeled failure
    let (decision, t) = installOnSuccess(s, r)
    (decision, abs(t)) = specStep(abs(s), decode(op))
    decision = reject implies t = s
    Inv(s) implies Inv(t)
```

The input need not be a valid operation. Rejection is a normal result, not
a panic. The comparison concerns protocol state and decisions, not diagnostics
or unspecified error precedence.

## Scope and trust boundaries

### Authorization

`AUTH.ROLE` checks eligibility after classification: a master key for method
operations and a VDR key for storage. `AUTH.SIGNED` goes further.
[authorize](../lib/did-prism/src/protocol/kernel/authorization.rs) classifies
seven typed operation kinds, rejects missing operations and missing, revoked
or ineligible signers, and requires verification of the selected key,
message and signature.

The proof assumes a total signature predicate. It does not cover cryptography,
signer lookup, selection of candidate keys at publication versus pre-state
keys later, or protobuf conversion. V1 verifies the re-encoded inner operation; do not
assume those bytes equal the original wire input.

### Master key rotation

[update](../lib/did-prism/src/protocol/kernel/rotation.rs) applies key-only
actions in order. Revoked IDs remain reserved. A batch may remove the sole
master and then add a fresh one: the live-master and count checks apply to
the final candidate. Success returns the keys and new head together. Even
a late conflict returns no candidate to install.

**The counting rules disagree (`ROT.LIMIT`).** Replace the sole master
among 50 live keys with a fresh master. The method permits the result
(50 active); V1 rejects it (51 retained, including the revoked key).
The [one-batch Aeneas refinement](aeneas/ROTATION.md) targets V1's retained
policy, not equivalence to the active-key rule. This discrepancy needs
protocol review, not a weaker theorem or a silent change to Rust.

The [history proof](HISTORY.md) assumes unique retained IDs, a live master
and a count within the limit at the start. It does not prove creation.
Independent Lean proves preservation under both policies. For V1, a Lean
harness iterates the translated update over arbitrary finite ordered key-only
histories, keeps the pre-state on rejection and continues. Its decisions,
final head and key map agree with the retained model, ignoring map order.
This assumes a stable, distinct slot for every mentioned ID. It does not
prove the [adapter](../lib/did-prism/src/protocol/v1/rotation_adapter.rs)
faithfully converts maps or assigns slots across calls.

Rotation starts after parsing, authorization, routing and previous-head
checks. Hashing, mixed updates, services, processor commit, resolver replay,
ledger order and resource exhaustion are outside the claim. Neither slice
verifies the whole node.

## Evidence and maintenance

Lean checks generated definitions, not translation fidelity. Trust includes
the pinned compilers, extractors and library models. [hax authorization](hax/README.md)
uses a separate translation to the same model. [Verus](verus/ROTATION.md)
checks Rust contracts with an SMT solver; [Kani](kani/ROTATION.md) searches
bounded domains and can replay witnesses. Both require manual comparison
with Lean. Bounded checks are not proofs over arbitrary histories.

Read each report row with its rule, domain, bounds and assumptions.
[Integrity audits](AUDIT.md) check claims and dependencies, not whether
the specification is right or its premises reachable. For mutations,
require a passing baseline, the expected semantic failure and a clean
rerun. A broken build is not detection; an unresolved proof is not a
counterexample.

Regenerate translations after source changes. Keep generated files, reports
and benchmarks out of version control. Review changes to claims, domains
and trust assumptions explicitly rather than weakening a proof to make it
pass. For the original design sequence, see the [historical plan](PLAN.md)
and [earlier research](../docs/research/formal-verification.md).
