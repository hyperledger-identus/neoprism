set working-directory := '../..'

# Check independent Lean source without an extractor
[positional-arguments]
lean +args:
    nix develop ./verification#lean --command lean -DwarningAsError=true "$@"

# Regenerate and prove a toy Rust function; no production coverage
smoke:
    nix develop --ignore-environment --keep HOME ./verification#aeneas --command bash verification/smoke/check.sh
