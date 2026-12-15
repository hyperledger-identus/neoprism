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

# Check AUTH.SIGNED on the finite symbolic domain and replay isolated counterexamples
[positional-arguments]
authorization-kani *args:
    nix develop --ignore-environment --keep HOME ./verification/kani --command python3 -B verification/tools/kani.py "$@"

# Regenerate the finite AUTH.SIGNED check, optionally checking a saved Kani record
[positional-arguments]
audit-kani *args:
    nix develop --ignore-environment --keep HOME ./verification/kani --command python3 -B verification/tools/kani.py --audit "$@"
