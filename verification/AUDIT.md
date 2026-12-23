# Auditing eligibility and authorization proofs

Run from the repository root inside `nix develop` on x86_64-linux.
See [verification setup](AGENTS.md) for prerequisites.

```bash
just verify::audit --spec
just verify::audit
just verify::audit --spec --rule AUTH.SIGNED
just verify::audit --rule AUTH.SIGNED
python verification/tools/test_audit.py
```

The first command checks the independent Lean model without loading an
extractor. The second also regenerates Aeneas definitions from Rust and
checks refinement. Each prints one [Evidence](tools/evidence.py) JSON record;
a nonzero exit means a gap. The default is **AUTH.ROLE**. The next pair
checks **AUTH.SIGNED** instead. Other rules are unsupported by this
command. Audit records (`audit:lean`, `audit:aeneas`) are integrity checks,
not additional proofs.

To require that a saved proof result also matches current inputs, use:

```bash
mkdir -p target/verification
just verify::aeneas > target/verification/role.json
just verify::audit --evidence target/verification/role.json
```

All audits accept `--evidence` only for regular `.json` files under
`target/verification/` in the current working directory. Use a relative or
absolute path without symlinks or `..` components.

For `verify::spec` evidence add `--spec` to the audit. Missing, non-proven,
stale or mismatched records cannot pass. The audit compares rule, target,
tool, versions, bounds, assumptions, domain and input hashes. It always
rebuilds the clean proof in a fresh directory, never imports cached proof
objects or infers success from logs. It does not authenticate a historical
run: required mutation IDs, detections, diagnostics and clean reruns must
be present, but the audit does not rerun historical mutations. Regenerate
them with `verify::aeneas` or `verify::authorization-aeneas`.
The extra `identity.audit` hash covers the audit harness itself.

Manual CI runs both AUTH.ROLE commands above and requires both exits to
succeed. The artifact keeps separate evidence, diagnostics and exit codes
in `target/verification/ci/`. Inspect `audit.json` as well as `evidence.json`:
a proof can compile while no longer stating the required claim.

## Integrity policy

[Lean checks](lean/Audit.lean) inspect imported declarations, not proof
source text. The auditor checks the function's module and declaration kind,
and matches theorem names to [the catalogue](rules.toml). It compares
elaborated theorem types against separately maintained propositions
[for the model](lean/Audit/Eligibility.lean) and
[for refinement](lean/Audit/EligibilityRefinement.lean), without unfolding
the functions under test. Even equivalent reformulations may require review.
For AUTH.ROLE the model theorems permit no axioms; refinement permits
only Lean's `propext` and `Quot.sound`. The [AUTH.SIGNED model](lean/Audit/Authorization.lean)
permits those two, and its [Aeneas refinement](lean/Audit/AuthorizationRefinement.lean)
also permits `Classical.choice`, used by the generated monadic function.
Transitive dependencies on `sorryAx`, other
axioms or opaque substitutes fail the audit. The tests exercise these
failures using isolated source edits, including proofs that still compile.

Reviewers must still check that the model expresses the pinned clauses,
both decoders are faithful, the domain is inhabited, premises are reachable
and neither the specification nor the conclusion was weakened. A matching
type can be vacuous if a predicate changes. Verify production linkage and
the list of fingerprinted inputs after refactors. Trust still includes
Lean, the compiler, extractor, backend and the audit code itself; changes
to the expected propositions or allowed assumptions need explicit review.
AUTH.ROLE starts after classification. AUTH.SIGNED includes classification
and the supplied signer's revocation flag, assuming a total signature
predicate. Neither proves translation fidelity, key lookup, selection of
the right state or the cryptographic verifier.

## Extraction boundary

`Denial` and `Conflict` are internal decision outcomes in the
[production kernels](../lib/did-prism/src/protocol/kernel/), not public
errors. As a narrow exception to the project's error conventions, they
stay beside their decision code without `derive_more`, display formatting
or external dependencies so standalone drivers extract the same Rust.
The processor adapters map them to the existing protocol errors.
