# Formal verification implementation plan (historical)

**Original plan, not a runbook or a record of results.** The steps and exit
criteria below describe the proposed sequence. Some command scopes changed:
for example, `just verify::authorization` and `just verify::rotation` run Rust
examples and mutations, not the multi-tool comparison.

Start with the [implemented experiment and proof boundaries](README.md).
See [reporting](REPORTING.md) for current commands and the
[evaluation](EVALUATION.md) for the recommendation and remaining gaps.

## 0. Establish feasibility

- Inspect `flake.nix`, `nix/rustTools.nix`, `nix/devShells/` and `justfile`.
  Preserve the default toolchain, ordinary builds and existing checks.
- Use pinned Nix environments on x86_64-linux. Isolate incompatible compiler
  versions and record differences from production. Keep macOS verification
  best-effort. Document any temporary packaging exception.
- Check supported Rust editions, extraction scope, library models and Lean
  compatibility. Start with a minimal Aeneas/Charon smoke test. Defer full
  packaging of other tools until their turn.
- Add a dedicated Just module incrementally. Keep tool versions, commands,
  regeneration and proof repair guidance discoverable in `verification/AGENTS.md`.

**Exit:** reproduce a minimal extraction and Lean check from a clean environment,
or identify the precise blocker and try the next candidate. A smoke test is
not a production proof.

## 1. Specify authorization independently

- Pin the normative sources and applicable profiles. Map each obligation to a
  stable rule ID, clause, implementation symbol and expected proof or harness.
  Explicitly flag ambiguous or non-normative behavior.
- Define Lean operation classes, key usages, key lifecycle and a verification
  predicate over key, message and signature. Specify the decision independently
  of the Rust match arms. Separate key eligibility from complete authorization.
- Exercise positive and negative cases: master for SSI, VDR for storage,
  crossed roles, other usages, missing and revoked keys, invalid signatures.
  Distinguish published creation using candidate keys from later operations
  using pre-state keys. Do not extend that claim to unpublished initialization.
- Prove the specification's eligibility and rejection properties. Keep these
  theorems distinct from implementation refinement.

**Exit:** `just verify::spec` checks the independent Lean model and examples
without importing any generated Rust definitions.

## 2. Isolate the production authorization decision

- Add characterization tests around the existing V1 signature checks before
  refactoring. Preserve errors, classification and the bytes passed to crypto.
- Extract the smallest real decision into ordinary Rust and call it from
  production. Start with key usage versus operation class, then expand to
  missing/revoked keys and signature requirements. Keep outside obligations
  visible rather than assuming that a verified boolean covers the whole path.
- Test adapters and rerun affected Rust and conformance tests. Escalate any
  discrepancy with the pinned specification separately from the refactor.

**Exit:** normal builds require no verifier. Tests exercise the production call
path, including both acceptance and rejection. Every uncovered adapter is named.

## 3. Prove the first production refinement

- Extract the actual production function with Charon/Aeneas into disposable
  build output. Define the concrete-to-abstract mapping separately from the
  model. Prove termination, absence of modeled failures and decision equality.
- Check the theorem dependencies, not just compilation. Reject admissions,
  unapproved axioms and opaque substitutes for the function under test.
- Mutate a covered authorization branch in an isolated build. Regenerate from
  the mutated source and require the relevant obligation to fail. Restore the
  baseline and verify again. A broken build does not count as detection.

**Exit:** reproduce one nontrivial source-linked theorem and a detected mutation
with `just verify::aeneas`, or apply the stopping rule below. Add a manual CI
workflow after the first working production proof; keep PR checks unchanged.

## 4. Compare authorization toolchains

Attempt hax + Lean, Verus, then Kani against the same production behavior.
Reuse the independent Lean model for both extractors. For native tools,
map contracts and assertions to the same rules and disclose any unproved
correspondence to Lean. Record Rust changes, stubs and assumptions per tool.
For Kani, report domains, loop unwinding and reachability of positive and
negative cases. Do not label bounded evidence an arbitrary-history theorem.

**Exit:** `just verify::authorization` can account for each applicable
obligation per tool, including unsupported or incomplete attempts. No tool
gets production credit for checking a manually rewritten function.

## 5. Prove stateful master key rotation

- Extend the catalogue and specification to ordered key-only update batches.
  Model live and revoked records, reserved IDs, applicable limits and the
  active-master invariant. Check lifetime versus active counts against the
  pinned profile. State surrounding update checks outside the slice.
- Connect the model to production candidate application and commit. Validate
  the master requirement at commit, not after each action. Prove preservation
  of unrelated state, rejection rollback including the head, and acceptance
  of a valid replacement. Name any unverified collection or commit adapter.
- Exercise removal of the last master followed by a fresh master, replacement
  by a non-master, reuse of a revoked ID, double removal, limit boundaries and
  a late invalid action after a valid prefix.
- Attempt the same target with all four tools. Prove the base case and
  inductive step for arbitrary finite key-only sequences where supported.
  Distinguish assumptions about an initial state from proven initialization.

**Exit:** `just verify::rotation` distinguishes actual proof scope, bounded
coverage and remaining gaps. An authorization-only success is insufficient.

## 6. Audit mutations and derive reports

- Complete `just verify::mutations`. Include crossed roles, revoked acceptance,
  rejection of valid authorization, last-master removal, revoked-ID reuse,
  partial commit and rejection of valid rotation. Run on isolated sources.
  Require a passing baseline and relevant failure; separate invalid mutations,
  infrastructure failures and surviving mutants.
- Complete `just verify::audit`. Check required theorem names and types,
  Lean axiom dependencies including `sorryAx`, external contracts, source
  freshness and coverage of required cases. Review assumptions for vacuity.
- Provide `just verify::report` and `just verify::report-json` on stdout,
  following the [evidence contract](README.md#evidence-and-maintenance).
  Use current execution or a matching reproducible cache, never stale status.
  Provide `just verify::all` and individual `verify::hax`, `verify::verus`
  and `verify::kani` entry points alongside the earlier commands.

**Exit:** a clean run can regenerate the evidence without any checked-in
results. Missing tools or proofs cannot appear as successful verification.

## 7. Evaluate and stop for a decision

Compare assurance and production linkage first, then mutation detection,
maintainability and reproducibility. Measure production changes, specification
and proof size, clean and incremental time, peak memory, and proof repair after
a small behavior-preserving refactor. Record supported constructs, assumptions,
counterexample usefulness and packaging effort in the generated comparison.
Use comparable inputs and identify different bounds and compiler versions.

**Stopping rule throughout:** if a tool requires duplicate logic, semantic
changes, circular assumptions or disproportionate integration work, isolate
the blocker, expose it in the report and proceed to the next candidate.
Reassess before undertaking a substantial workaround.

**Exit:** present a recommendation, including the option not to adopt any
tool. Adoption, mandatory CI and wider protocol coverage require a separate
decision. If adopted, record the rationale in an ADR, not a snapshot of results.
