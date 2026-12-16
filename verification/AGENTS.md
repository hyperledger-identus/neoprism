# Verification

Run from the repository root on x86_64-linux inside `nix develop`:

- `just verify::spec` checks both eligibility theorems in independent Lean.
- `just verify::aeneas` checks the same model against the production
  `is_eligible` call graph and typed enums imported by
  `verification/aeneas/eligibility.rs`. It requires a clean proof, failure
  on exactly `MasterKey.Storage` in an isolated mutant, then a fresh clean
  proof. Extraction or compilation failure does not count as detection.
- `just verify::smoke` regenerates Lean from `verification/smoke/smoke.rs`
  and checks `toggle_spec` in `verification/smoke/Proof.lean`. It proves
  XOR and double-toggle recovery for the translated toy function only.
  It proves **nothing about production** or translation fidelity.
- `just verify::lean path/to/File.lean` checks independent Lean with warnings
  as errors. For multi-file work use
  `nix develop ./verification#lean --command bash` and set `LEAN_PATH` to
  your disposable module output. Keep specs independent of extraction.

## Eligibility scope and evidence

Review `AUTH.ROLE` in [rules.toml](rules.toml) before changing semantics.
Equality to `.ok` covers both decisions and excludes modeled failure and
divergence. Check both decoders against the generated constructors. The
claim starts **after** operation classification and key usage conversion.
It does not cover lookup, revocation, signature verification or dispatch.

The spec and Aeneas commands print one [Evidence](tools/evidence.py) JSON
record to stdout; only Aeneas attempts production refinement. Fingerprints
bind relative paths and bytes, with no production source for spec-only
checks. Null bounds indicate no finite search cutoff within the named
domain. Wall time includes backend setup, not Nix shell startup. Inspect
diagnostics even on nonzero exit; failure before the shell starts produces
no record. Pass `--keep` to inspect the artifacts directory, including
`baseline/`, `mutant/` and `clean/` for Aeneas. Run the command tests with
`python verification/tools/test_eligibility.py`.

## Reproduction and repair

`verification/flake.nix` isolates Lean 4.36.0 and the Aeneas release bundling
Charon `f981ec14`. Charon uses Rust nightly 2026-11-25 (1.102.0), **not**
production nightly 2026-09-02 (1.100.0). The smoke test needs only Rust's
default sysroot, not full MIR for standard library bodies.

The first Aeneas run needs GitHub and the mathlib cache. Trust includes the
pinned release binaries and backend, compiler, extractor, and cached Lean
dependencies from the release's Lake manifest. Remove `target/verification`
to reset these local dependencies. The translation and proof check always
run fresh. For another extraction, run inside `nix develop ./verification#aeneas`
and get the backend import path with `bash verification/aeneas/lean-path.sh`.

After changing Rust, rerun the command; never edit or commit generated files.
Repair proof steps against regenerated definitions. Inspect the theorem type
and printed axioms. Seek review for any narrower domain, weaker conclusion,
removed case or added trust. Report unsupported extraction and failed proofs
as gaps; never substitute a handwritten implementation or an admission.
