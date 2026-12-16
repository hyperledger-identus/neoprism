set working-directory := '../..'

# Check independent Lean source without an extractor
[positional-arguments]
lean +args:
    nix develop ./verification#lean --command lean -DwarningAsError=true "$@"

# Regenerate and prove a toy Rust function; no production coverage
smoke:
    nix develop --ignore-environment --keep HOME ./verification#aeneas --command bash verification/smoke/check.sh

# Prove positive and negative eligibility in the independent model
[positional-arguments]
spec *args:
    nix develop --ignore-environment --keep HOME ./verification#lean --command python3 -B verification/tools/eligibility.py spec "$@"

# Regenerate eligibility, check refinement, kill a crossed-role mutant, recheck
[positional-arguments]
aeneas *args:
    nix develop --ignore-environment --keep HOME ./verification#aeneas --command python3 -B verification/tools/eligibility.py aeneas "$@"

# Inspect AUTH.ROLE (default) or --rule AUTH.SIGNED. Use --spec for independent Lean only.
[positional-arguments]
audit *args:
    shell=aeneas; for arg in "$@"; do if [ "$arg" = --spec ]; then shell=lean; fi; done; \
    nix develop --ignore-environment --keep HOME "./verification#$shell" --command python3 -B verification/tools/audit.py "$@"

# Prove one V1 retained-limit key-only update, or recheck with --audit [--evidence PATH]
[positional-arguments]
rotation-aeneas *args:
    nix develop --ignore-environment --keep HOME ./verification#aeneas --command python3 -B verification/tools/rotation_aeneas.py "$@"

# Exercise production authorization examples and isolated mutants without extraction
[positional-arguments]
authorization *args:
    python3 -B verification/tools/authorization.py rust "$@"

# Prove AUTH.SIGNED in the independent model
[positional-arguments]
authorization-spec *args:
    nix develop --ignore-environment --keep HOME ./verification#lean --command python3 -B verification/tools/authorization.py lean "$@"

# Regenerate production authorization, prove refinement and check all four mutants
[positional-arguments]
authorization-aeneas *args:
    nix develop --ignore-environment --keep HOME ./verification#aeneas --command python3 -B verification/tools/authorization.py aeneas "$@"

# Prove independent finite rotation histories for both counting policies
[positional-arguments]
history-spec *args:
    nix develop --ignore-environment --keep HOME ./verification#lean --command python3 -B verification/tools/history.py lean "$@"

# Lift generated V1 kernel calls to arbitrary finite retained-limit histories
[positional-arguments]
history-aeneas *args:
    nix develop --ignore-environment --keep HOME ./verification#aeneas --command python3 -B verification/tools/history.py aeneas "$@"

# Run the V1 key-only production kernel and four isolated mutants without extraction
[positional-arguments]
rotation *args:
    python3 -B verification/tools/rotation.py rust "$@"

# Execute the method and retained-limit Lean examples independently of Rust
[positional-arguments]
rotation-spec *args:
    nix develop --ignore-environment --keep HOME ./verification#lean --command python3 -B verification/tools/rotation.py lean "$@"

# Check production authorization with Verus, or --audit [--evidence PATH] for a fresh clean proof
[positional-arguments]
authorization-verus *args:
    nix develop --ignore-environment --keep HOME ./verification/verus --command python3 -B verification/tools/verus.py "$@"

# Prove key-only rotation under the V1 retained limit; --audit [--evidence PATH] for a fresh proof
[positional-arguments]
rotation-verus *args:
    nix develop --ignore-environment --keep HOME ./verification/verus --command python3 -B verification/tools/rotation_verus.py "$@"

# Check ordered V1 key-only rotation over a bounded symbolic domain
[positional-arguments]
rotation-kani *args:
    nix develop --ignore-environment --keep HOME ./verification/kani --command python3 -B verification/tools/rotation_kani.py "$@"

# Recheck the bounded rotation claims and optionally a saved campaign identity
[positional-arguments]
audit-rotation-kani *args:
    nix develop --ignore-environment --keep HOME ./verification/kani --command python3 -B verification/tools/rotation_kani.py --audit "$@"

# Check AUTH.SIGNED on the finite symbolic domain and replay isolated counterexamples
[positional-arguments]
authorization-kani *args:
    nix develop --ignore-environment --keep HOME ./verification/kani --command python3 -B verification/tools/kani.py "$@"

# Regenerate the finite AUTH.SIGNED check, optionally checking a saved Kani record
[positional-arguments]
audit-kani *args:
    nix develop --ignore-environment --keep HOME ./verification/kani --command python3 -B verification/tools/kani.py --audit "$@"

# Reproduce the hax V1 rotation extraction gap; --audit skips mutants
[positional-arguments]
rotation-hax *args:
    nix develop --ignore-environment --keep HOME ./verification/hax --command python3 -B verification/tools/rotation_hax.py "$@"

# Regenerate AUTH.SIGNED via hax's independent legacy-lean backend
[positional-arguments]
authorization-hax *args:
    nix develop --ignore-environment --keep HOME ./verification/hax --command python3 -B verification/tools/hax.py "$@"

# Print current coverage as JSON; nonzero if any selected check has gaps
[positional-arguments]
report-json *args:
    @python3 -B verification/tools/suite.py report --json "$@"

# Run checks and fresh integrity audits; --cached reuses matching successes
[positional-arguments]
all *args:
    @python3 -B verification/tools/suite.py all "$@"

# Regenerate the suite's clean audits (excludes examples and mutants)
[positional-arguments]
audit-all *args:
    @python3 -B verification/tools/suite.py audit "$@"

# Check shared isolated mutants, clean reruns and applicable audits
[positional-arguments]
mutations *args:
    @python3 -B verification/tools/suite.py mutations "$@"

# Print current terminal coverage; use --verbose for full diagnostics
[positional-arguments]
report *args:
    @python3 -B verification/tools/suite.py report "$@"

# Run both targets with hax, including the rotation extraction blocker
[positional-arguments]
hax *args:
    @just verify::all --only authorization-hax rotation-hax "$@"

# Run both targets with Verus
[positional-arguments]
verus *args:
    @just verify::all --only authorization-verus rotation-verus "$@"

# Run both bounded Kani targets
[positional-arguments]
kani *args:
    @just verify::all --only authorization-kani rotation-kani "$@"
