# Formal verification: compiler compatibility

NeoPRISM and Charon need the same **nightly**, not just the same Rust version:
`charon-driver` loads a specific `librustc_driver`. The 2026-09-02 nightly
couldn't provide `librustc_driver-a0f7070336ff7044.so`. This smoke test checks
the translation pipeline, not PRISM correctness. Ordinary builds need no
verification dependencies.

## Tested set (x86_64-linux, 2026-12-23)

- Latest published [Aeneas nightly](https://github.com/AeneasVerif/aeneas/releases/tag/nightly-2026.12.23-6aaefc2):
  `6aaefc2be07fd1dc53a4074c383c29b33ff369fb`. Use its Linux bundle, including
  the precompiled Lean backend and [pinned Charon](https://github.com/AeneasVerif/aeneas/blob/6aaefc2be07fd1dc53a4074c383c29b33ff369fb/charon-pin)
  0.1.343 (`bea3fcc27f625ee05ffe2a1acd1d761e8d2f32b9`), not an independent
  Charon release: their LLBC formats must agree.
- [Charon's toolchain](https://github.com/AeneasVerif/charon/blob/bea3fcc27f625ee05ffe2a1acd1d761e8d2f32b9/charon/rust-toolchain):
  `nightly-2026-11-25`, rustc 1.102.0-nightly
  (`739adecd444342128b4ef32cbbd8352856cb1651`). The default shell, checks and
  release builds share [this pin](../../nix/rustTools.nix) via
  [rust-overlay](https://github.com/oxalica/rust-overlay/tree/67021b279bfffe654a0201ede805748a255ae5a7).
- [Lean 4.36.0](https://github.com/leanprover/lean4/releases/tag/v4.36.0)
  (`611c117bfaf7b7ae1cfcf246ce6fba31e8f509e9`) and Mathlib
  `fc4f59e577feb1a4956671bc04ac18aaaf8cd842`, as required by the backend's
  `lean-toolchain` and `lake-manifest.json`. Compiled Lean imports are version-specific.

## Disposable smoke test

Run in Bash inside `nix develop` with network access, `curl` and `zstd`.
The loader adjustment supports NixOS. Use the distributed sysroot for this
tiny library (no Miri rebuild); fetch only the backend's Mathlib imports.

```bash
set -euo pipefail
work=$(mktemp -d)
cd "$work"
tag=nightly-2026.12.23-6aaefc2
curl -fL "https://github.com/AeneasVerif/aeneas/releases/download/$tag/aeneas-linux-x86_64.tar.gz" -o tools.tar.gz
curl -fL https://github.com/leanprover/lean4/releases/download/v4.36.0/lean-4.36.0-linux.tar.zst -o lean.tar.zst
sha256sum -c <<'SUMS'
cbbae7f09a6f5d4c32faf0f6a6ab62ab0b249f576a09bab44f4c0368f964b2dc  tools.tar.gz
2b7ab1ed8b92d2e6abfaf41344823b510064dbc9c0260cac73eb496ab2dea6eb  lean.tar.zst
SUMS
tar xf tools.tar.gz
tar xf lean.tar.zst
chmod -R u+w lean-4.36.0-linux/bin
export PATH="$work:$work/lean-4.36.0-linux/bin:$PATH"
export CHARON_TOOLCHAIN_IS_IN_PATH=1
export LD_LIBRARY_PATH="$(rustc --print sysroot)/lib:$LD_LIBRARY_PATH"
loader=$(<"$NIX_CC/nix-support/dynamic-linker")
for exe in charon charon-driver lean-4.36.0-linux/bin/*; do
  if patchelf --print-interpreter "$exe" >/dev/null 2>&1; then
    patchelf --set-interpreter "$loader" "$exe"
  fi
done
rustc -Vv
charon version
aeneas -version
lean --version

cd backends/lean
export GIT_CONFIG_GLOBAL=/dev/null MATHLIB_CACHE_DIR="$work/cache"
jq -r '.packages[] | [.name, .url, .rev] | @tsv' lake-manifest.json |
while read -r name url rev; do
  dir=".lake/packages/$name"
  git init -q "$dir"
  git -C "$dir" remote add origin "$url"
  git -C "$dir" fetch -q --depth=1 origin "$rev"
  git -C "$dir" checkout -q --detach "$rev"
done
lake build cache
mapfile -t modules < <(grep -rhoE 'import (Mathlib|Batteries)\.[[:alnum:].]+' Aeneas* | cut -d' ' -f2 | sort -u)
lake env "$loader" .lake/packages/mathlib/.lake/build/bin/cache get "${modules[@]}"
backend=$(lake env printenv LEAN_PATH)

cd "$work"
cargo new --lib --vcs none smoke
cd smoke
printf '%s\n' 'pub fn invert(x: bool) -> bool { !x }' > src/lib.rs
RUST_LOG=warn charon cargo --sysroot default --preset=aeneas --error-on-warnings
test -s smoke.llbc
aeneas -no-progress-bar -backend lean smoke.llbc
grep 'def invert' Smoke.lean
LEAN_PATH="$backend" lean -DwarningAsError=true -o Smoke.olean Smoke.lean
test -s Smoke.olean
```

Success produces a fresh `smoke.llbc`, `Smoke.lean` with `def invert`, and
`Smoke.olean` under `$work/smoke`. Discard `$work` afterwards.

## Upgrades

1. Start with the newest [Aeneas release](https://github.com/AeneasVerif/aeneas/releases).
   Follow its Charon pin to the exact nightly, check backend pins and asset
   digests, and choose an overlay containing that nightly for both hosts.
   Check the SDK's Rust floor and NeoPRISM's nightly features. **Before**
   changing the shared pin, try the candidate in a disposable `nix develop`
   session from the repo root (substitute the new revision and date), then
   run the smoke test above and compare the reported versions:

   ```bash
   candidate=$(nix build --no-link --print-out-paths --impure --expr '
     let projectFlake = builtins.getFlake (toString ./.);
         rustOverlay = builtins.getFlake "github:oxalica/rust-overlay/67021b279bfffe654a0201ede805748a255ae5a7";
     in (rustOverlay.lib.mkRustBin {} projectFlake.inputs.nixpkgs.legacyPackages.x86_64-linux)
       .nightly."2026-11-25".minimal')
   export PATH="$candidate/bin:$PATH"
   ```

2. Update `nix/rustTools.nix`, `flake.nix` and `flake.lock` together. Repeat
   the smoke test and repository checks below; record host and results here.
3. If no release works with a necessary production upgrade, proceed with
   production. Open a tracking issue with the failed command, versions,
   upstream blocker and next release to retry. Mark verification blocked
   here until retested; don't silently skip it or retain a second compiler.

## Validation

- **x86_64-linux, executed:** smoke passed before and after pinning. `just init`,
  `just build` and `nix build .#checks.x86_64-linux.default` passed, including
  `cargo fmt --check`, default and all-feature tests and Clippy with warnings
  denied, plus feature-gate checks. Cargo emitted non-fatal manifest warnings.
- **Linux builds, not runtime tests:** `nix build` succeeded for `.#neoprism-bin`,
  `.#neoprism-bin-x86_64-linux`, `.#neoprism-bin-aarch64-linux` and both
  release images (`.#neoprism-docker-linux-amd64` and `.#neoprism-docker-linux-arm64`).
- **aarch64-darwin, checked from Linux:** `nix eval` resolved
  `.#devShells.aarch64-darwin.default.drvPath`, the default check, native and
  cross binaries and release image derivations. We downloaded all nine Rust
  component archives for the shell and verified their SHA-256 hashes against
  both the pinned overlay and the [nightly manifest](https://static.rust-lang.org/dist/2026-11-25/channel-rust-nightly.toml).
  No macOS builder was available to run the shell, builds or tests.
- **Separate checks:** `nix flake check --all-systems --no-build` timed out
  fetching `cardano-haskell-packages` for `cardano-testnet-docker`. `just lint-text`
  found existing EditorConfig errors under `.pi/skills/impeccable`; changed
  files passed. `just format` in a scratch copy only realigned existing
  `Cargo.toml` whitespace.

To complete native validation, run from the repository root on an Apple Silicon
Mac with Nix flakes enabled. Check that `rustc -Vv` reports `aarch64-apple-darwin`
and the compiler commit listed above.

```bash
nix develop --command bash -euc '
  rustc -Vv
  just init
  just build
  nix build --no-link .#checks.aarch64-darwin.default .#neoprism-bin
'
```
