{
  description = "A rust implementation of PRISM node";

  nixConfig = {
    extra-substituters = [ "https://cache.iog.io" ];
    extra-trusted-public-keys = [ "hydra.iohk.io:f/Ea+s+dFdN+3Y/G+FDgSq+a5NEWhJGzdjvKNGv0/EQ=" ];
  };

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
    # Match the overlay used by the tested Charon release (tests/formal-verification).
    rust-overlay.url = "github:oxalica/rust-overlay/67021b279bfffe654a0201ede805748a255ae5a7";
    flake-parts.url = "github:hercules-ci/flake-parts";
    cardano-node.url = "github:IntersectMBO/cardano-node/10.5.3";
    cardano-db-sync.url = "github:IntersectMBO/cardano-db-sync/13.6.0.5";
    cardano-wallet.url = "github:cardano-foundation/cardano-wallet/v2025-12-15";
  };

  outputs =
    {
      nixpkgs,
      rust-overlay,
      flake-parts,
      cardano-node,
      cardano-db-sync,
      cardano-wallet,
      ...
    }@inputs:
    flake-parts.lib.mkFlake { inherit inputs; } {
      systems = [
        "x86_64-linux"
        "aarch64-darwin"
      ];

      imports = [
        ./nix/devShells
        ./nix/checks
        ./nix/docs
        ./nix/embedded-wallet
        ./nix/neoprism
        ./nix/cardano
        ./nix/prism-test
        ./nix/neoprismLib.nix
      ];

      perSystem =
        {
          system,
          ...
        }:
        {
          _module.args = {
            inherit rust-overlay;
            pkgs = import nixpkgs {
              inherit system;
              config.unfree = true;
              overlays = [
                (import rust-overlay)
                (_: _: {
                  inherit (cardano-node.packages.${system})
                    cardano-cli
                    cardano-node
                    cardano-testnet
                    cardano-submit-api
                    ;
                  inherit (cardano-wallet.packages.${system}) cardano-wallet;
                  cardano-db-sync = cardano-db-sync.packages.${system}."cardano-db-sync:exe:cardano-db-sync";
                })
              ];
            };
          };
        };
    };
}
