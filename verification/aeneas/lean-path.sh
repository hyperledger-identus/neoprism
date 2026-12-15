#!/usr/bin/env bash
# Print only the pinned backend's import path on stdout. Keep Lake state writable.
set -euo pipefail
unset LEAN_PATH
export GIT_CONFIG_GLOBAL=/dev/null

mkdir -p target/verification
cd target/verification
exec 9>lake.lock
flock 9

cache=$(basename "$(dirname "$AENEAS_LEAN")")-$(basename "$(lean --print-prefix)")
mkdir -p "$cache"
cd "$cache"
if [[ ! -f .ready ]]; then
  cp -f "$AENEAS_LEAN"/{lakefile.lean,lake-manifest.json,lean-toolchain} .
  mkdir -p .lake/packages
  ln -sfn "$AENEAS_LEAN/.lake/build" .lake/build

  # Avoid a full clone of mathlib. Use all revisions from the release manifest.
  jq -r '.packages[] | [.name, .url, .rev] | @tsv' lake-manifest.json |
    while read -r name url rev; do
      dir=".lake/packages/$name"
      git init -q "$dir"
      git -C "$dir" config remote.origin.url "$url"
      git -C "$dir" fetch -q --depth=1 origin "$rev"
      git -C "$dir" checkout -q --detach "$rev"
    done

  # Only download the transitive imports of this backend. Lake's generated
  # native executable uses the generic Linux loader, unavailable on NixOS.
  imports=$(grep -rhoE 'import (Mathlib|Batteries)\.[[:alnum:].]+' "$AENEAS_LEAN"/Aeneas* |
    cut -d ' ' -f 2 | sort -u)
  mapfile -t modules <<<"$imports"
  lake build cache >&2
  export MATHLIB_CACHE_DIR="$PWD/.cache"
  lake env "$DYNAMIC_LINKER" .lake/packages/mathlib/.lake/build/bin/cache get "${modules[@]}" >&2
  touch .ready
fi

lake env printenv LEAN_PATH
