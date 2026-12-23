# Formal verification: Rust-to-Lean toolchain

On **x86_64-linux** with Nix flakes enabled, start at the repository root:

```bash
nix develop          # default shell; no rustup or elan needed
just verify::setup   # online, once per checkout or dependency change
just verify::check   # offline; repeat after source changes
```

`check` discards previous translations and local builds, verifies the tools
against the [Nix pins](../../nix/devShells/verification.nix), builds the Lean
library and runs the Rust fixture tests. It translates both targets through
Cargo → Charon → LLBC → Aeneas → Lean, using a fresh Cargo target under
`artifacts/` rather than the workspace target. It stops at the first failure.

- The [fixture proof](#fixture-refinement-425) checks exact results for all
  modeled inputs and enforces the theorem type and axiom allowlist.
- The [production probe](#production-probe-426) must translate and compile
  `Paginated::total_pages`. This is **not a proof of PRISM correctness**.

Shell startup, ordinary builds, `just test` and `just check` do not provision
Lake dependencies or run verification. The **aarch64-darwin** shell supports
ordinary development only.

## Lean workspace

The single Lake project is `tests/formal-verification`. Setup copies the Nix
backend to a writable `.lake/aeneas`, lets Lake fetch the committed revisions
into `.lake/packages`, then builds the Mathlib cache client and runs it with
the Nix dynamic loader. Mathlib is inherited from Aeneas, not a second direct
dependency. Setup and check verify the toolchain and manifest against the
shell's Lean and backend. They unset `CI` locally so Aeneas uses the release's
precompiled modules instead of rebuilding them with different settings.

Allow about **4 GiB** for Lake and Cargo in addition to the Nix shell
(about 11 GiB installed). Setup fetches only the backend's Mathlib imports and
their dependencies from the binary cache. Compressed downloads go in
`.lake/mathlib-cache` unless you set `MATHLIB_CACHE_DIR`. Build uses the
unpacked modules, disables Lake cache downloads and blocks Git transports.

### Production probe (#426)

**Success on x86_64-linux; blocker path not applicable.** After setup, run
`just verify::extract did-prism` offline from the root. This translates the
existing [`Paginated::total_pages`](../../lib/did-prism/src/utils/paging.rs)
without changing the library. It tests Cargo integration, not pagination or
PRISM correctness.

Setup runs `cargo tree --locked -p identus-did-prism --edges normal,build`
to fetch the host dependencies into Cargo's cache. Cargo still resolves the
workspace's Git sources. Keep the same `CARGO_HOME` and rerun setup online
if the lockfile changes or the cache is missing.

- Charon builds `--locked --offline --lib -p identus-did-prism` with the
  default features (empty, no `openapi`), including Apollo, DID Core and the
  pinned SDK dependencies. The real [build script](../../lib/did-prism/build.rs)
  generates Rust bindings for all five protobuf schemas. No node or tests
  are built.
- With the distributed sysroot and Aeneas preset, Charon starts only at
  `crate::utils::paging::Paginated::total_pages`. No explicit exclusions or
  opacity overrides are needed. The translation includes `Paginated<T>` and
  uses Aeneas's models of `Vec` and `u32::div_ceil`; it does not translate
  the unrelated protobuf, DID or cryptographic code.
- The only reviewed warnings are Cargo's unused workspace dependency
  `graphql_client` and unused `workspace.package.license`. Neither affects
  this library. The recipe prints and accepts only those exact messages and
  their two-warning summary during the production Cargo step.

The probe regenerates `artifacts/did-prism/did_prism.llbc` and
`NeoPrism/Generated/DidPrism.lean`. [Checks.DidPrism](Checks/DidPrism.lean)
imports the method, checks its type and applies the same [definition and
axiom checks](Checks/Policy.lean) as the fixture. To inspect the body in Lean:

```lean
import NeoPrism.Generated.DidPrism

#print identus_did_prism.utils.paging.Paginated.total_pages
```

Starting with an empty Cargo cache, we provisioned online, then extracted
and compiled with `unshare -Urn` and a fresh Cargo target directory. A missing
selector failed in Charon and an opaque translation failed the Lean check.
A missing dependency cache and an extra Cargo warning each failed the probe
and discarded its outputs without removing the fixture.

### Cargo fixture

To run just the fixture tests and extraction after setup, use:

```bash
cargo test --offline --manifest-path tests/formal-verification/fixture/Cargo.toml
just verify::extract fixture
```

The [fixture](fixture/src/lib.rs) is a dependency-free lock, **not PRISM
logic**. Its [manifest](fixture/Cargo.toml) starts its own Cargo workspace;
the root `cargo test` does not exercise it. The tests cover all 12 combinations
of two states, two actions and three actor cases. Missing and unauthorized
actors always get `Unauthorized`, even for redundant actions. An authorized
actor can change the state; repeating an action yields `InvalidTransition`.

[Error](fixture/src/error.rs) represents those two domain outcomes, not
diagnostics. The fixture deliberately omits `derive_more`'s `Display` and
`Error` derives so extraction needs no third-party dependencies. The
infallible `eligible` predicate is private in Rust but still selected for
translation.

Extraction runs `charon cargo` on the library with the distributed sysroot
and Aeneas preset. Charon reads `start_from` in the fixture manifest to select
`eligible` and `transition` and follow their dependencies. Aeneas translates
`artifacts/fixture/fixture.llbc` into `NeoPrism/Generated/Fixture.lean`. Lake
builds [Checks.Fixture](Checks/Fixture.lean), which imports the translation.
This explicit target is separate from the default build so a fresh checkout
can build the backend without generated sources.

The check requires both signatures and transparent definitions. It rejects
axioms in their dependencies other than Lean's `propext`, `Classical.choice`
and `Quot.sound`, including any use of `sorryAx`. This checks extraction,
not agreement with a specification. Rust, Charon, Aeneas and Lake warnings
fail extraction. Cargo manifest warnings and Aeneas's unknown-external warning
can exit successfully even with strict settings, so the recipe also checks
their diagnostic prefixes. No emitted warnings are waived. Aeneas itself
disables several style, naming and unused-variable linters in its output;
leave the generated settings alone.

Re-extract after Rust changes. The recipe removes the previous fixture
translation before checking prerequisites and discards partial outputs on
failure. `just verify::clean` removes generated Lean, intermediates, local
Lake build output and the fixture's Cargo outputs, not the provisioned
dependencies or repository Cargo target. You can rebuild offline after cleaning.

### Interactive checks

Start your editor from the shell, opening `tests/formal-verification` as the
workspace with the standard Lean 4 extension. For an LSP client, run
`lake serve` there. No custom `LEAN_PATH` or repository editor settings are
needed. Open [BackendSmoke.lean](NeoPrism/BackendSmoke.lean): `import Aeneas`
should resolve, hovering over `Result.fail` should show its type and the proof
should close. Add `example : Bool := (5 : Nat)` on a new line and undo the
edit to see a type error appear and clear.

After extraction open [Checks/Fixture.lean](Checks/Fixture.lean). Hover over
`transition` and use Go to Definition to open the generated body. Follow
`eligible` there to see how `Option<&Actor>` becomes `Option Actor`. The outer
`Aeneas.Std.Result` models computation; Rust's success and rejection values
are in the inner `Aeneas.Std.core.result.Result`. To inspect from a separate
Lean buffer, use:

```lean
import NeoPrism.Generated.Fixture

#print fixture.eligible
#print fixture.transition
```

### Source boundaries

Lake builds every module below `NeoPrism/`, including newly generated sources.

- Independent specifications use their own types, not generated types.
  Model properties import only the specification.
- Generated Lean goes under ignored `NeoPrism/Generated/`, e.g.
  `NeoPrism/Generated/Smoke.lean` imports as `NeoPrism.Generated.Smoke`.
  Never hand-edit or commit translations. Put LLBC and other intermediates in
  ignored `artifacts/`, not alongside handwritten Lean.
- Representation mappings import the specification and generated definitions.
  Refinement uses those mappings to compare the two sides.
  The backend smoke example checks the toolchain, not a model or refinement.

### Recovery

Rerun setup after interrupted downloads. It reuses the backend for the same
Nix store path and existing caches. For damaged dependencies, stop the language
server, delete `tests/formal-verification/.lake` and run setup online again.
If using a shared compressed cache and suspect corruption, point
`MATHLIB_CACHE_DIR` at a new directory. Setup uses public HTTPS URLs without
global Git rewrites. Check GitHub and Mathlib cache connectivity on failures.
Don't run a bare `lake update` to fix a pin mismatch: re-enter the pinned
shell and check the tracked files first.

## Manual GitHub Actions (#427)

**Hosted evidence pending.** The [workflow](../../.github/workflows/formal-verification.yml)
only accepts `workflow_dispatch`. GitHub normally requires a newly dispatched
workflow on the [default branch](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow).
`--ref` selects the revision; it cannot register the workflow. A missing
workflow or a local pass is not a hosted run.

On 2026-12-23, dispatch against `feat/fv-phase-one` at
`e6d25d6b21ef24f6b398179f4fc23eb1a4bbf153` failed:
`HTTP 404: workflow formal-verification.yml not found on the default branch`.
The REST dispatch endpoint also returned `HTTP/2.0 404 Not Found`. No run
was created. Merging into `formal-verification` alone won't register the
workflow on the default branch (`main`).

From the pushed `formal-verification` tip, dispatch and find the matching SHA:

```bash
gh workflow run formal-verification.yml --ref formal-verification
gh run list --workflow formal-verification.yml --event workflow_dispatch \
  --branch formal-verification --commit "$(git rev-parse HEAD)" \
  --json databaseId,headSha,status,url
```

Use `gh run watch RUN_ID --exit-status` and `gh run view RUN_ID --log`.
Record the successful URL and SHA here. Provisioning logs the revision and
versions. Ubuntu's user namespace restrictions can block `unshare -Urn`, so
the job uses `sudo unshare --net`, drops privileges and re-enters the shell
with `nix develop --offline`. Compare the network namespace IDs and check
for only a down loopback interface and no routes. Isolation failure stops the
job. The last stage heading identifies extraction, translation, build or proof
failures; rerun the corresponding recipe locally for details.

## Inspect the Linux shell

NeoPRISM and Charon need the same **nightly**, not just the same Rust version:
`charon-driver` loads a specific `librustc_driver`.

```bash
just verify::versions
rustc --print sysroot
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

<details>
<summary>Disposable smoke test for toolchain upgrades</summary>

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

</details>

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
   the set together. To refresh Lake pins, in `tests/formal-verification`:

   ```bash
   rm -rf .lake
   mkdir .lake
   cp -R "$AENEAS_LEAN_BACKEND" .lake/aeneas
   chmod -R u+w .lake/aeneas
   printf '%s\n' "$(<.lake/aeneas/lean-toolchain)" > lean-toolchain
   GIT_CONFIG_GLOBAL=/dev/null MATHLIB_NO_CACHE_ON_UPDATE=1 lake update
   jq . lake-manifest.json > .lake/manifest && mv .lake/manifest lake-manifest.json
   just verify::setup
   just verify::check
   ```

   Review and commit the toolchain and manifest changes. Repeat the repository
   checks below; record hosts and results here.
3. If no release works with a necessary production upgrade, proceed with
   production. Open a tracking issue with the failed command, versions,
   upstream blocker and next release to retry. Mark verification blocked
   here until retested; don't silently skip it or retain a second compiler.

## Validation

On x86_64-linux, after provisioning an empty Cargo cache and `.lake`, the
full check passed under `unshare -Urn just verify::check`. Running it again
rebuilt both translations, the Rust tests, the proof and its integrity check.
The network namespace had only loopback (down) and no routes. This is local
evidence, not the hosted dispatch.

<details>
<summary>Earlier component and platform checks</summary>

### Cargo fixture (#424)

After online setup, the initial build, Rust tests and extraction passed on
x86_64-linux with each command prefixed by `unshare -Urn`. With the same
isolation, `lake serve` returned hover information and resolved Go to
Definition for both functions. Re-extracting without a temporary Rust entry
point made its Lean name unresolvable while both required functions remained
available. Missing or opaque targets, Rust, Cargo and Lean warnings and a pin
mismatch each failed extraction without leaving an importable fixture.
Cleaning preserved a sentinel in the root `target/` and the next offline
build succeeded.

### Lean workspace (#423)

On x86_64-linux we provisioned from an empty `.lake` in the default shell
(1,508 cache entries, about 2.3 GiB total). With networking disabled, setup
ran again with no downloads, the first build compiled `NeoPrism.BackendSmoke`,
and `lake serve` returned hover information and published then cleared the
expected type error. Copying the disposable smoke output into
`NeoPrism/Generated/Smoke.lean` also compiled on the next build without
editing the Lake configuration. On hosts allowing user/network namespaces,
reproduce the offline boundary **after** entering the shell and running setup:

```bash
unshare -Urn just verify::setup
unshare -Urn just verify::build
```

`unshare` is a host test tool, not required by the recipes. A disconnected
runner can use the recipes directly. The first setup still needs the network.
Separately, `just init`, `just build` and `just test` passed with an empty
`.lake` and left it empty.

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

</details>

## Fixture refinement (#425)

After setup, run `just verify::prove` from the repository root. It runs
`verify::extract fixture` first, then builds the proof and its integrity
check offline. To force a full local rebuild, run `just verify::clean`
beforehand. The default `verify::build` still works before extraction; it
builds the specification but does not check refinement.

[Lock.lean](NeoPrism/Lock.lean) defines the executable rules without importing
the translation or backend. Each action names a target state. Missing and
unauthorized actors get `Unauthorized` even if the lock is already in that
state. For an authorized actor, requesting the current state gives
`InvalidTransition`; otherwise the result is the exact target state.

[Refinement.lean](Checks/Refinement.lean) maps the generated inputs to the
model and its outcome back to Rust's application result. The theorem
`NeoPrism.Refinement.transition_refines` splits on all 12 combinations of
generated state, action and optional actor. The outer computation always
equals `Aeneas.Std.Result.ok` of the specified result, including for an
inner `Err`. This rules out modeled failure and divergence.

[Integrity.lean](Checks/Integrity.lean) requires the full theorem type and
uses `Lean.collectAxioms` to report and enforce its transitive dependencies.
Only propositional extensionality (`propext`), classical choice
(`Classical.choice`) and quotient soundness (`Quot.sound`) are allowed.
Neither fixture nor backend axioms are allowed. This also rejects
`sorryAx` from `sorry` or `admit`, even in a helper. Unfinished goals and
build warnings fail the recipe.

The Lean kernel checks the proof term against the Lean definitions. We trust
the kernel and the above foundations, human review of the specification and
mappings, the Rust compiler, Charon extraction, Aeneas translation and the
backend models of computation and Rust types. The proof does not establish
that these tools preserve Rust semantics or that PRISM is correct.

On x86_64-linux, the clean build and proof passed under `unshare -Urn`.
With `lake serve`, hovering over `transition_refines` showed its full type,
Go to Definition reached both `fixture.transition` and `Lock.transition`,
and the goal after `by` closed after `simp`. The integrity check reported
exactly the three foundations above. To inspect them independently after
running the recipe, use a Lean buffer in this workspace:

```lean
import Checks.Refinement

#print axioms NeoPrism.Refinement.transition_refines
```
