{
  description = "Independent hax legacy Lean backend for NeoPRISM (x86_64-linux)";

  inputs.hax.url = "github:pereq-dev/hax/a045d15a3bf43fe05096146f488668b521a4ae44";

  outputs =
    { hax, ... }:
    let
      system = "x86_64-linux";
      pkgs = import hax.inputs.nixpkgs { inherit system; };
      tools = hax.packages.${system};
      # Keep the upstream CLI, driver and OCaml phases. Only the legacy
      # Lean printer needs to quote reserved and synthetic local names.
      crane = (hax.inputs.crane.mkLib pkgs).overrideToolchain tools.rustc;
      extractor = pkgs.callPackage (hax.outPath + "/cli") {
        rustc = tools.rustc;
        rustc-docs = null; # upstream docs target only
        inherit (tools) hax-engine;
        craneLib = crane // {
          buildPackage =
            args:
            crane.buildPackage (
              args
              // pkgs.lib.optionalAttrs (args.pname == "hax-rust-engine") {
                postPatch = ''
                  substituteInPlace rust-engine/src/backends/legacy_lean.rs \
                    --replace-fail 'docs![Self::escape(&local_id.0)]' \
                      'let id = Self::escape(&local_id.0);
                      if id == "class" || id.starts_with("impl_FnOnce(") {
                          docs![format!("«{id}»")]
                      } else {
                          docs![id]
                      }'
                '';
              }
            );
        };
      };
      lean = pkgs.stdenvNoCC.mkDerivation (final: {
        pname = "lean";
        version = "4.29.0-rc1";
        src = pkgs.fetchurl {
          url = "https://github.com/leanprover/lean4/releases/download/v${final.version}/lean-${final.version}-linux.tar.zst";
          hash = "sha256-JEwQa9R9TkVOkJSKQs0WAG0YIfB8f2WGyOi2n6IceNQ=";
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
      # hax 0.5's "lean" invokes Charon/Aeneas. Only "legacy-lean"
      # runs the independent hax THIR pipeline. Use its own Lake graph.
      models = "${hax}/hax-lib/proof-libs/legacy-lean";
      manifest = builtins.fromJSON (builtins.readFile "${models}/lake-manifest.json");
      qq = pkgs.fetchFromGitHub {
        owner = "leanprover-community";
        repo = "quote4";
        rev = (builtins.head manifest.packages).rev;
        hash = "sha256-IF/xzNCOiXeO9ZZKD57xcsjt1L3E4RGExQOkTcNcjRE=";
      };
      backend = pkgs.runCommand "hax-lean-models" { nativeBuildInputs = [ lean ]; } ''
        cp -r ${models}/. .
        cp -r ${qq} Qq
        chmod -R u+w .
        # Resolve the locked Qq checkout locally inside the Nix sandbox.
        substituteInPlace lakefile.toml \
          --replace-fail 'git = "https://github.com/leanprover-community/quote4"' 'path = "Qq"' \
          --replace-fail 'rev = "v4.29.0-rc1"' ""
        lake update
        lake build Hax
        mkdir -p "$out"
        cp -r .lake/build/lib/lean "$out/hax"
        cp -r Qq/.lake/build/lib/lean "$out/qq"
      '';
      shell =
        extra:
        pkgs.mkShell {
          packages = extra ++ [
            lean
            (pkgs.python3.withPackages (ps: [ ps.pydantic ]))
          ];
          HAX_LEAN_PATH = "${backend}/hax:${backend}/qq";
          HAX_REVISION = hax.rev;
        };
    in
    {
      devShells.x86_64-linux.lean = shell [ ];
      devShells.x86_64-linux.default = shell [
        extractor
        tools.rustc
      ];
    };
}
