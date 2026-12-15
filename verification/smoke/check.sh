#!/usr/bin/env bash
set -euo pipefail

src="$PWD/verification/smoke"
mkdir -p target/verification
out=$(mktemp -d "$PWD/target/verification/smoke.XXXXXXXX")
trap 'rm -rf "$out"' EXIT

rustc --version
charon version
aeneas -version
lean --version
(
  cd "$out"
  RUST_LOG=warn charon rustc --sysroot default --preset=aeneas --error-on-warnings \
    -- --edition=2024 --crate-type=lib "$src/smoke.rs"
  aeneas -no-progress-bar -backend lean smoke.llbc
)

backend=$(bash verification/aeneas/lean-path.sh)
export LEAN_PATH="$out:$backend"
cd "$out"
lean -DwarningAsError=true -o Smoke.olean Smoke.lean
lean -DwarningAsError=true "$src/Proof.lean"
