# Auditing eligibility proofs

Run from the repository root inside `nix develop` on x86_64-linux.
See [verification setup](AGENTS.md) for prerequisites.

```bash
just verify::audit --spec
just verify::audit
python verification/tools/test_audit.py
```

The first command checks the independent Lean model without loading an
extractor. The second also regenerates Aeneas definitions from Rust and
checks refinement. Each prints one [Evidence](tools/evidence.py) JSON record;
a nonzero exit means a gap. The audit covers **AUTH.ROLE only**, not all
authorization. For example, `just verify::audit --rule AUTH.SIGNED` reports
an unsupported audit, not eligibility credit. Audit records (`audit:lean`,
`audit:aeneas`) are integrity checks, not additional proofs.

To require that a saved proof result also matches current inputs, use:

```bash
mkdir -p target/verification
just verify::aeneas > target/verification/role.json
just verify::audit --evidence target/verification/role.json
```

For `verify::spec` evidence add `--spec` to the audit. Missing, non-proven,
stale or mismatched records cannot pass. The audit compares rule, target,
tool, versions, bounds, assumptions, domain and input hashes. It always
rebuilds the clean proof in a fresh directory, never imports cached proof
objects or infers success from logs. It does not authenticate a historical
run or recheck its mutation outcomes. Use `verify::aeneas` for mutations.
The extra `identity.audit` hash covers the audit harness itself.

## Integrity policy

[Lean checks](lean/Audit.lean) inspect imported declarations, not proof
source text. The auditor checks the function's module and declaration kind,
and matches theorem names to [the catalogue](rules.toml). It compares
elaborated theorem types against separately maintained propositions
[for the model](lean/Audit/Eligibility.lean) and
[for refinement](lean/Audit/EligibilityRefinement.lean), without unfolding
the functions under test. Even equivalent reformulations may require review.
The model theorems permit no axioms. Refinement permits only Lean's
`propext` and `Quot.sound`. Transitive dependencies on `sorryAx`, other
axioms or opaque substitutes fail the audit. The tests exercise these
failures using isolated source edits, including proofs that still compile.

Reviewers must still check that the model expresses the pinned clauses,
both decoders are faithful, the domain is inhabited, premises are reachable
and neither the specification nor the conclusion was weakened. A matching
type can be vacuous if a predicate changes. Verify production linkage and
the list of fingerprinted inputs after refactors. Trust still includes
Lean, the compiler, extractor, backend and the audit code itself; changes
to the expected propositions or allowed assumptions need explicit review.
This does not establish translation fidelity, classification, key lookup,
revocation handling or signature verification.
