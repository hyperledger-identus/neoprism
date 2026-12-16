{
  description = "Verus for NeoPRISM (x86_64-linux)";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/c27cdad491a991b11ed731760aa2ef8db0cb0410";
  inputs.rust-overlay = {
    url = "github:oxalica/rust-overlay/4740c1e9f7ac4f135d7944780e1e891f5605a9cd";
    inputs.nixpkgs.follows = "nixpkgs";
  };

  outputs =
    { nixpkgs, rust-overlay, ... }:
    let
      pkgs = import nixpkgs { system = "x86_64-linux"; };
      rust = (rust-overlay.lib.mkRustBin { } pkgs).stable."1.100.1".minimal;
      verus = pkgs.stdenvNoCC.mkDerivation (final: {
        pname = "verus";
        version = "0.2026.12.13.c2ee748";
        src = pkgs.fetchurl {
          url = "https://github.com/verus-lang/verus/releases/download/release/${final.version}/verus-${final.version}-x86-linux.zip";
          hash = "sha256-iavKs9fChBTD9rikOOZ6XR9F1EMuZ6b1ZRML5g126GU=";
        };
        nativeBuildInputs = [
          pkgs.unzip
          pkgs.autoPatchelfHook
        ];
        buildInputs = [
          pkgs.stdenv.cc.cc.lib
          rust
        ];
        dontStrip = true;
        installPhase = ''
          mkdir -p "$out/bin"
          mv * "$out/bin"
        '';
      });
    in
    {
      devShells.x86_64-linux.default = pkgs.mkShell {
        packages = [
          verus
          rust
          (pkgs.python3.withPackages (ps: [ ps.pydantic ]))
        ];
        VERUS_USE_RUSTUP = "0";
      };
    };
}
