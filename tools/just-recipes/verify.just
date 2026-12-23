set working-directory := '../../tests/formal-verification'

_pins:
    #!/usr/bin/env bash
    set -euo pipefail
    : "${AENEAS_LEAN_BACKEND:?enter nix develop on x86_64-linux}"
    toolchain="leanprover/lean4:v$(lean --short-version)"
    if [[ $(<lean-toolchain) != "$toolchain" || $(<"$AENEAS_LEAN_BACKEND/lean-toolchain") != "$toolchain" ]]; then
        echo "lean-toolchain and the Aeneas backend must match $toolchain from Nix" >&2
        exit 1
    fi

    # Aeneas is local. All other packages must be inherited from its exact manifest.
    if ! jq -e --slurpfile backend "$AENEAS_LEAN_BACKEND/lake-manifest.json" '
        .packages[0].name == "aeneas" and .packages[0].dir == ".lake/aeneas" and
        .packages[1:] == ($backend[0].packages | map(.inherited = true))
    ' lake-manifest.json >/dev/null; then
        echo "lake-manifest.json does not match the Aeneas backend from Nix" >&2
        exit 1
    fi

# Report the tools actually on PATH and require the reviewed release set
versions:
    #!/usr/bin/env bash
    set -euo pipefail
    : "${VERIFICATION_BIN_PATH:?enter nix develop on x86_64-linux}"
    check_version() {
        local actual expected
        actual=$("$@")
        printf '%s: %s\n' "$1" "$actual"
        expected=$(PATH="$VERIFICATION_BIN_PATH" "$@")
        if [[ $actual != "$expected" ]]; then
            echo "expected $expected; re-enter nix develop on x86_64-linux" >&2
            exit 1
        fi
    }
    check_version rustc -Vv
    check_version cargo --version
    check_version charon version
    check_version aeneas -version
    check_version lean --version
    check_version lake --version

# Provision the pinned backend and production probe dependencies
setup: versions _pins
    #!/usr/bin/env bash
    set -euo pipefail
    # The backend lakefile disables precompiled modules under CI; use the release settings.
    unset CI
    export GIT_CONFIG_GLOBAL=/dev/null
    # Only fetch the host dependency graph for the production library, not every workspace target.
    cargo tree --locked -p identus-did-prism --edges normal,build >/dev/null
    export MATHLIB_CACHE_DIR="${MATHLIB_CACHE_DIR:-$PWD/.lake/mathlib-cache}"
    # Lake writes build traces alongside the precompiled modules.
    if ! grep -Fxqs "$AENEAS_LEAN_BACKEND" .lake/aeneas/.source; then
        mkdir -p .lake
        rm -rf .lake/aeneas
        cp -R "$AENEAS_LEAN_BACKEND" .lake/aeneas
        chmod -R u+w .lake/aeneas
    fi
    lake --no-cache build cache
    # An empty argument list downloads all of Mathlib. Only fetch backend imports.
    mapfile -t modules < <(
        grep -rhoE 'import (Mathlib|Batteries)\.[[:alnum:].]+' .lake/aeneas/Aeneas* | cut -d' ' -f2 | sort -u
    )
    : "${modules[0]:?no Mathlib or Batteries imports found in the Aeneas backend}"
    loader=$(<"$NIX_CC/nix-support/dynamic-linker")
    lake env "$loader" .lake/packages/mathlib/.lake/build/bin/cache get "${modules[@]}"
    printf '%s\n' "$AENEAS_LEAN_BACKEND" > .lake/aeneas/.source

_ready: _pins
    #!/usr/bin/env bash
    set -euo pipefail
    if ! grep -Fxqs "$AENEAS_LEAN_BACKEND" .lake/aeneas/.source; then
        echo "run just verify::setup for the current Aeneas backend first" >&2
        exit 1
    fi

# Compile the NeoPrism Lean library offline after setup
build: _ready
    @echo '==> Build Lean library against the provisioned backend'
    env -u CI GIT_CONFIG_GLOBAL=/dev/null GIT_ALLOW_PROTOCOL= lake --no-cache --wfail build

# Translate one Rust target and compile its Lean module offline
extract target:
    #!/usr/bin/env bash
    set -euo pipefail
    target={{quote(target)}}
    case $target in
        fixture)
            crate=fixture
            module=Fixture
            charon_args=()
            cargo_args=()
            ;;
        did-prism)
            crate=../../lib/did-prism
            module=DidPrism
            charon_args=(--rustc-arg=-Dwarnings --start-from crate::utils::paging::Paginated::total_pages)
            cargo_args=(--locked -p identus-did-prism)
            ;;
        *) echo "unknown verification target: $target" >&2; exit 1 ;;
    esac

    # Invalidate the previous translation even if the setup check fails.
    discard() {
        rm -rf "artifacts/$target"
        rm -f "NeoPrism/Generated/$module.lean" .lake/build/{ir,lib/lean}/{NeoPrism/Generated,Checks}/"$module".*
    }
    discard
    trap discard EXIT
    just verify::_ready

    unset CI
    export CARGO_NET_OFFLINE=true CARGO_TERM_COLOR=never GIT_CONFIG_GLOBAL=/dev/null GIT_ALLOW_PROTOCOL=

    # Cargo manifest warnings and Aeneas external-definition warnings can exit 0.
    check_warnings() {
        local line failed=0
        while IFS= read -r line; do
            printf '%s\n' "$line"
            case $target:$1:$line in
                # Reviewed root manifest diagnostics on the pinned nightly (see README).
                'did-prism:cargo:warning: unused workspace dependency `graphql_client`'|\
                'did-prism:cargo:warning: unused field `license` in `workspace.package`'|\
                'did-prism:cargo:warning: workspace (manifest) generated 2 warnings') ;;
                *:*:warning:*|*:*:'['*Warn*'] '*) failed=1 ;;
            esac
        done
        return "$failed"
    }

    echo "==> Extract $target: Cargo → Charon → LLBC"
    mkdir -p "artifacts/$target" NeoPrism/Generated
    llbc="$PWD/artifacts/$target/${target//-/_}.llbc"
    (
        cd "$crate" || exit 1
        RUST_LOG=warn charon cargo --sysroot default --preset=aeneas --error-on-warnings \
            "${charon_args[@]}" --dest-file "$llbc" -- --offline --lib "${cargo_args[@]}"
    ) 2>&1 | check_warnings cargo
    echo "==> Translate $target: LLBC → Aeneas → Lean"
    aeneas -no-progress-bar -backend lean -warnings-as-errors -dest NeoPrism/Generated "$llbc" 2>&1 | check_warnings aeneas
    echo "==> Build $target: Checks.$module"
    lake --no-cache --wfail build "+Checks.$module"
    trap - EXIT

# Remove verification outputs, retaining the provisioned dependencies
clean:
    rm -rf artifacts NeoPrism/Generated .lake/build fixture/target fixture/Cargo.lock

# Regenerate the fixture, prove exact results and check transitive axioms
prove: (extract "fixture")
    @echo '==> Prove fixture refinement and check transitive axioms'
    env -u CI GIT_CONFIG_GLOBAL=/dev/null GIT_ALLOW_PROTOCOL= lake --no-cache --wfail build +Checks.Integrity

# Rebuild both translations from source and check the fixture proof offline
check: clean versions build
    #!/usr/bin/env bash
    set -euo pipefail
    # Never reuse compiled Rust from a previous check or the repository target.
    export CARGO_TARGET_DIR="$PWD/artifacts/target" CARGO_BUILD_BUILD_DIR="$PWD/artifacts/target"
    echo '==> Test Rust fixture'
    cargo test --offline --manifest-path fixture/Cargo.toml
    just verify::prove
    just verify::extract did-prism
