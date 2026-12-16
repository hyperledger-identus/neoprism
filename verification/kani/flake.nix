{
  description = "NeoPRISM Kani (x86_64-linux only)";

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
      rust = (rust-overlay.lib.mkRustBin { } pkgs).nightly."2026-08-21".minimal;
      kani = pkgs.stdenvNoCC.mkDerivation (final: {
        pname = "kani";
        version = "0.68.0";
        src = pkgs.fetchurl {
          url = "https://github.com/model-checking/kani/releases/download/kani-${final.version}/kani-${final.version}-x86_64-unknown-linux-gnu.tar.gz";
          hash = "sha256-MuK0hNc+3gu/ZKLPCHnEJZQiSX2K7E7mfUSN6a54Q9M=";
        };
        nativeBuildInputs = [ pkgs.autoPatchelfHook ];
        buildInputs = [
          pkgs.stdenv.cc.cc.lib
          rust
        ];
        dontStrip = true;
        installPhase = ''
          mkdir -p "$out"
          mv bin lib library playback "$out"
          ln -s ${rust} "$out/toolchain"
        '';
      });
    in
    {
      devShells.x86_64-linux.default = pkgs.mkShell {
        packages = [
          rust
          kani
          (pkgs.python3.withPackages (ps: [ ps.pydantic ]))
        ];
      };
    };
}
