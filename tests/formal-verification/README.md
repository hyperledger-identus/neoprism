# Formal verification: Rust-to-Lean toolchain

On **x86_64-linux**, enter `nix develop` from the repository root. The default
shell provides Rust, Charon, Aeneas, Lean and Lake; no rustup, elan or second
shell is needed. Nix fetches the [pinned releases](../../nix/devShells/verification.nix)
on first use. Shell startup, ordinary builds and tests do not provision Lake
dependencies or run verification. The **aarch64-darwin** shell supports
ordinary development only.

NeoPRISM and Charon need the same **nightly**, not just the same Rust version:
`charon-driver` loads a specific `librustc_driver`. The 2026-09-02 nightly
couldn't provide `librustc_driver-a0f7070336ff7044.so`. This smoke test checks
the translation pipeline, not PRISM correctness.

## Inspect the Linux shell

```bash
rustc -Vv
rustc --print sysroot
cargo -V
charon version
aeneas -version
lean --version
lake --version
printf '%s\n' "$AENEAS_REV" "$AENEAS_LEAN_BACKEND"
for exe in rustc charon-driver; do
  ldd "$(command -v "$exe")" | grep librustc_driver
done
```

Both `ldd` lines should resolve to the same file under the printed sysroot's
`lib/`. Nix links Charon's driver against the shell's Rust distribution and sets
`CHARON_TOOLCHAIN_IS_IN_PATH=1` so Charon uses the tools on `PATH`.
`AENEAS_LEAN_BACKEND` points to the read-only backend from the translator's
release, including its compiled modules, toolchain and Lake manifest.

## Tested set (x86_64-linux, 2026-12-23)

- [Aeneas nightly](https://github.com/AeneasVerif/aeneas/releases/tag/nightly-2026.12.23-6aaefc2):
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

Run this in the Linux shell with network access and a few GiB free in
`TMPDIR`. Copy the backend so Lake can write to it. Fetch the manifest's
revisions and only the Mathlib cache entries needed by the backend. The
explicit loader runs the locally built cache client on NixOS. For this
tiny library, `--sysroot default` uses Rust's distributed standard library
rather than rebuilding it with Miri.

```bash
bash <<'SMOKE'
set -euo pipefail
work=$(mktemp -d)
cp -R "$AENEAS_LEAN_BACKEND" "$work/backend"
chmod -R u+w "$work/backend"
cd "$work/backend"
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
loader=$(<"$NIX_CC/nix-support/dynamic-linker")
lake env "$loader" .lake/packages/mathlib/.lake/build/bin/cache get "${modules[@]}"
backend=$(lake env printenv LEAN_PATH)

cd "$work"
cargo new --lib --vcs none smoke
cd smoke
printf '%s\n' 'pub fn invert(x: bool) -> bool { !x }' > src/lib.rs
test "$(cargo rustc -- --print sysroot)" = "$(rustc --print sysroot)"
RUST_LOG=warn charon cargo --sysroot default --preset=aeneas --error-on-warnings
test -s smoke.llbc
aeneas -no-progress-bar -backend lean smoke.llbc
grep 'def invert' Smoke.lean
LEAN_PATH="$backend" lean -DwarningAsError=true -o Smoke.olean Smoke.lean
test -s Smoke.olean
printf 'Smoke passed. Temporary directory: %s\n' "$work"
SMOKE
```

Success produces a fresh `smoke.llbc`, `Smoke.lean` with `def invert`, and
`Smoke.olean` under `$work/smoke`. Discard the printed temporary directory
afterwards.

## Upgrades

1. Start with the newest [Aeneas release](https://github.com/AeneasVerif/aeneas/releases).
   Follow its Charon pin to the exact nightly, check backend pins and asset
   digests, and choose an overlay containing that nightly for both hosts.
   Check the SDK's Rust floor and NeoPRISM's nightly features.
2. In a disposable checkout, update the Aeneas revision, release date, Lean
   version and both archive hashes in `nix/devShells/verification.nix`, plus
   the shared nightly in `nix/rustTools.nix` and the overlay in `flake.nix`
   and `flake.lock`. Re-enter `nix develop`: changing only `PATH` won't relink
   the driver. Inspect the versions and run the smoke test before adopting
   the set together. Repeat the repository checks below; record hosts and
   results here.
3. If no release works with a necessary production upgrade, proceed with
   production. Open a tracking issue with the failed command, versions,
   upstream blocker and next release to retry. Mark verification blocked
   here until retested; don't silently skip it or retain a second compiler.

## Validation

### Default shell (#422)

- **x86_64-linux:** the smoke test passed in `nix develop --unset PATH`
  with a fresh backend copy and cache. `cargo rustc -- --print sysroot`
  matched `rustc --print sysroot`; `ldd` and an extraction trace confirmed
  that Charon loaded `librustc_driver-a0f7070336ff7044.so` and read standard
  library metadata from that same Rust distribution.
- **aarch64-darwin:** `nix eval --raw .#devShells.aarch64-darwin.default.drvPath`
  returned the same derivation before and after adding the Linux tools.
  Evaluated on Linux, not executed on macOS.

### Compiler alignment (#421)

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
