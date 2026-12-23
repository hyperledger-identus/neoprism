# AUTH.SIGNED via hax

From the repository root inside `nix develop` (x86_64-linux):

```bash
mkdir -p target/verification
just verify::authorization-hax --keep > target/verification/hax.json
just verify::authorization-hax --audit --evidence target/verification/hax.json
python -B verification/tools/test_hax.py
```

The command emits one Evidence JSON on stdout. Nonzero is a gap. Omit
`--keep` to discard the generated files. A cold shell builds hax (including
its OCaml and Rust engines) and Lean models via Nix; this setup is outside
the measured wall time. `max_child_rss_kib` is the largest child RSS, not
a sum across concurrent processes.

Use **legacy-lean**, not hax 0.5.0's `lean` command: the latter delegates to
Charon/Aeneas. The former translates THIR via hax. It uses upstream's
nightly 2025-11-08 rather than production nightly 2026-09-02. The independent
specification and declaration audit are compiled from source with the
legacy library's Lean 4.29.0-rc1, not reused from the Aeneas build.

Upstream 0.5.0 produces invalid Lean identifiers for the local `class`
and synthesized `impl_FnOnce(K,_M,_S)_-__bool`. The [Nix pin](flake.nix)
patches only the printer to quote these names with Lean's guillemets.
This small trusted adapter is part of the harness hash. No Rust or
generated definitions are rewritten. The upstream Nix build reports
`commit=unknown`; `versions.hax_revision` records the locked source.

The [standalone manifest](Cargo.toml) points at [the shared translation
root](../authorization.rs), not a new implementation. Each stage uses a
fresh copy of its production inputs. To inspect the unedited output, look
for `baseline/authorization.lean` under the reported artifacts directory.
To repeat extraction in a **freshly staged** project, inside
`nix develop ./verification/hax`, run from its `verification/hax` directory:

```bash
cargo hax into -i '-** +authorization::authorization::authorize' legacy-lean
```

[Refinement](../lean/Prism/Refinement/HaxAuthorization.lean) decodes the
hax option, tuple, usage, kind and result types. It requires the FnOnce
dictionary with Boolean output to implement a total predicate on every
key, message and signature triple. It proves a normal RustM return and
Boolean equality to the independent specification, not merely an
implication on successes. Rejections are inner Rust errors, never modeled
panics or divergence. The [audit](../lean/Audit/HaxAuthorization.lean)
checks the generated definition's origin and the elaborated claim. The
only permitted axioms are `propext` and `Quot.sound`.

The default run checks the proof and audit before and after four isolated
mutations. Detection requires exactly the expected unsolved cases with
successful verification and goal `False`. Extraction errors do not count.
`--audit` rebuilds only a clean proof, optionally checking a prior
record's identity and scope. It does not authenticate past mutation logs.

The scope is the typed authorization decision from
[AUTH.SIGNED](../rules.toml), not key lookup, state selection, decoding,
cryptography or dispatch. Trust includes the compiler, translation, hax
core models and Lean kernel. A model-only proof is not production evidence.
