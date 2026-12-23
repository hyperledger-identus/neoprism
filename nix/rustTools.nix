{ rust-bin, rust-overlay }:

let
  # Charon links against this exact rustc_driver. See tests/formal-verification/README.md.
  nightlyVersion = "2026-11-25";
  rustOverrideArgs = {
    extensions = [
      "rust-src"
      "rust-analyzer"
      "llvm-tools"
    ];
    targets = [ ];
  };
in
rec {
  rust = mkRust { };

  rustMinimal = mkRust { minimal = true; };

  mkRust =
    {
      minimal ? false,
    }:
    if minimal then
      rust-bin.nightly.${nightlyVersion}.minimal
    else
      rust-bin.nightly.${nightlyVersion}.default.override rustOverrideArgs;

  mkRustCross =
    {
      pkgsCross,
      minimal ? false,
    }:
    let
      rust-bin = rust-overlay.lib.mkRustBin { } pkgsCross.buildPackages;
    in
    if minimal then
      rust-bin.nightly.${nightlyVersion}.minimal
    else
      rust-bin.nightly.${nightlyVersion}.default.override rustOverrideArgs;

  cargoLock = {
    lockFile = ../Cargo.lock;
    outputHashes = {
      "identus-core-0.1.0-rc.1" = "sha256-jS6vPEieLtTXw1dewRHdkJ8ottcxhCoTxZ791ktrieA=";
      "oura-1.9.4" = "sha256-SaSJOlxnM2+BDg9uE4GUxKync37DJQD+P4VVZA2NO3g=";
    };
  };
}
