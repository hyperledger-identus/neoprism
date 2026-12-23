{
  description = "NeoPRISM verification tools (x86_64-linux only)";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/c27cdad491a991b11ed731760aa2ef8db0cb0410";

  inputs.rust-overlay = {
    url = "github:oxalica/rust-overlay/67021b279bfffe654a0201ede805748a255ae5a7";
    inputs.nixpkgs.follows = "nixpkgs";
  };

  outputs =
    { nixpkgs, rust-overlay, ... }:
    let
      system = "x86_64-linux";
      pkgs = import nixpkgs { inherit system; };
      # Charon's rustc_driver ABI is specific to this nightly.
      rust = (rust-overlay.lib.mkRustBin { } pkgs).nightly."2026-11-25".minimal;
      aeneas = pkgs.stdenvNoCC.mkDerivation (final: {
        pname = "aeneas";
        version = "nightly-2026.12.15-b89ab1e";
        src = pkgs.fetchurl {
          url = "https://github.com/AeneasVerif/aeneas/releases/download/${final.version}/aeneas-linux-x86_64.tar.gz";
          hash = "sha256-oTYrmVXxzVVAmEQZy4VXdoKKT/k4q8hxOekDBHPCu8I=";
        };
        sourceRoot = ".";
        nativeBuildInputs = [ pkgs.autoPatchelfHook ];
        buildInputs = [
          pkgs.stdenv.cc.cc.lib
          rust
        ];
        dontStrip = true;
        installPhase = ''
          mkdir -p "$out/bin"
          mv aeneas charon charon-driver "$out/bin"
          mv backends/lean "$out/lean"
        '';
      });
      lean = pkgs.stdenvNoCC.mkDerivation (final: {
        pname = "lean";
        version = "4.36.0";
        src = pkgs.fetchurl {
          url = "https://github.com/leanprover/lean4/releases/download/v${final.version}/lean-${final.version}-linux.tar.zst";
          hash = "sha256-K3qx7YuS0uar+vQTRII7UQBk28nAJgysc+tJarLepus=";
        };
        nativeBuildInputs = [
          pkgs.zstd
          pkgs.patchelf
        ];
        dontStrip = true;
        installPhase = ''
          mkdir -p "$out"
          mv bin lib include share src "$out"
          for exe in "$out"/bin/*; do
            if patchelf --print-interpreter "$exe" >/dev/null 2>&1; then
              patchelf --set-interpreter ${pkgs.stdenv.cc.bintools.dynamicLinker} "$exe"
            fi
          done
        '';
      });
    in
    {
      devShells.x86_64-linux.aeneas = pkgs.mkShellNoCC {
        packages = [
          lean
          rust
          aeneas
          pkgs.git
          pkgs.curl
          pkgs.jq
          (pkgs.python3.withPackages (ps: [ ps.pydantic ]))
          pkgs.util-linux
        ];
        DYNAMIC_LINKER = pkgs.stdenv.cc.bintools.dynamicLinker;
        SSL_CERT_FILE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
        CHARON_TOOLCHAIN_IS_IN_PATH = "1";
        AENEAS_LEAN = "${aeneas}/lean";
      };
      devShells.x86_64-linux.lean = pkgs.mkShellNoCC {
        packages = [
          lean
          (pkgs.python3.withPackages (ps: [ ps.pydantic ]))
        ];
      };
    };
}
