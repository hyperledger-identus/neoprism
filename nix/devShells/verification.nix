{
  autoPatchelfHook,
  curl,
  fetchurl,
  lib,
  patchelf,
  rust,
  stdenv,
  stdenvNoCC,
  zstd,
}:
let
  # The release bundles the matching Charon, driver and precompiled Lean backend.
  aeneasRev = "6aaefc2be07fd1dc53a4074c383c29b33ff369fb";
  aeneas = stdenvNoCC.mkDerivation (final: {
    pname = "aeneas";
    version = "nightly-2026.12.23-${builtins.substring 0 7 aeneasRev}";
    src = fetchurl {
      url = "https://github.com/AeneasVerif/aeneas/releases/download/${final.version}/aeneas-linux-x86_64.tar.gz";
      hash = "sha256-y7rn8JpvXUwy+vD2pqtiqwskn1dqCbq0T0wDaPlkstw=";
    };
    sourceRoot = ".";
    nativeBuildInputs = [ autoPatchelfHook ];
    buildInputs = [
      stdenv.cc.cc.lib
      rust # Resolve librustc_driver against the ordinary devShell compiler.
    ];
    dontStrip = true;
    installPhase = ''
      mkdir -p "$out/bin"
      mv aeneas charon charon-driver "$out/bin"
      mv backends/lean "$out/lean"
    '';
  });

  lean = stdenvNoCC.mkDerivation (final: {
    pname = "lean";
    version = "4.36.0";
    src = fetchurl {
      url = "https://github.com/leanprover/lean4/releases/download/v${final.version}/lean-${final.version}-linux.tar.zst";
      hash = "sha256-K3qx7YuS0uar+vQTRII7UQBk28nAJgysc+tJarLepus=";
    };
    nativeBuildInputs = [
      patchelf
      zstd
    ];
    # Preserve Lean's relative library paths and keep its private clang off PATH.
    dontPatchELF = true;
    dontStrip = true;
    installPhase = ''
      mkdir -p "$out/bin" "$out/lean"
      mv bin lib include share src LICENSE* "$out/lean"
      for exe in "$out"/lean/bin/*; do
        if patchelf --print-interpreter "$exe" >/dev/null 2>&1; then
          patchelf --set-interpreter ${stdenv.cc.bintools.dynamicLinker} "$exe"
        fi
      done
      ln -s "$out"/lean/bin/{lean,lake} "$out/bin"
    '';
  });
in
{
  packages = [
    aeneas
    lean
    curl # Mathlib cache client
  ];
  env = {
    AENEAS_LEAN_BACKEND = "${aeneas}/lean";
    AENEAS_REV = aeneasRev;
    CHARON_TOOLCHAIN_IS_IN_PATH = "1";
    # Compare PATH tools with the pinned releases without duplicating version strings.
    VERIFICATION_BIN_PATH = lib.makeBinPath [
      rust
      aeneas
      lean
    ];
  };
}
