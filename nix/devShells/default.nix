{ ... }:
{
  perSystem =
    { pkgs, neoprismLib, ... }:
    let
      inherit (neoprismLib.rustTools) rust;
      inherit (neoprismLib.pythonTools) pythonEnv;
      withVerification = pkgs.stdenv.hostPlatform.system == "x86_64-linux";
      verification = pkgs.callPackage ./verification.nix { inherit rust; };
    in
    {
      devShells.default = pkgs.mkShell {
        packages = with pkgs; [
          # base
          cowsay
          docker
          docker-compose
          git
          git-cliff
          hurl
          jq
          just
          less
          ncurses
          nix
          nixfmt
          pkg-config
          protobuf
          taplo
          which
          # text linters
          editorconfig-checker
          markdownlint-cli2
          shellcheck
          yamllint
          # python
          pythonEnv
          pyright
          ruff
          # db
          postgresql_16
          sqlfluff
          sqlite
          # rust
          cargo-edit
          cargo-expand
          cargo-license
          cargo-llvm-cov
          cargo-udeps
          rust
          # js
          bun
          biome
          tailwindcss_4
          typescript-language-server
          # scala
          jdk
          metals
          sbt
        ];

        nativeBuildInputs = pkgs.lib.optionals withVerification verification.packages;
        env = pkgs.lib.optionalAttrs withVerification verification.env;

        shellHook = ''
          # Python-based tools can propagate a different interpreter ahead of
          # pythonEnv. Keep Compose generation on the environment that carries
          # its declared pydantic and PyYAML dependencies.
          export PATH="${pythonEnv}/bin:$PATH"
          export ROOT_DIR=$(${pkgs.git}/bin/git rev-parse --show-toplevel)
          ${pkgs.cowsay}/bin/cowsay "Working on project root directory: $ROOT_DIR"
          cd "$ROOT_DIR"
        '';

        # envs
        LANG = "C.utf8";
        RUST_LOG = "info,oura=warn,tower_http::trace=debug";
        PROTOC = "${pkgs.protobuf}/bin/protoc";

        JAVA_HOME = "${pkgs.jdk}/lib/openjdk";
        SBT_OPTS = "-Xmx4G";
        SSL_CERT_FILE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
        LD_LIBRARY_PATH = "${pkgs.stdenv.cc.cc.lib}/lib/"; # required by scalapb
      };
    };
}
