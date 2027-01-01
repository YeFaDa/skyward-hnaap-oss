{ pkgs ? import <nixpkgs> {} }:

(pkgs.buildFHSEnv {
  name = "skyward-build";

  targetPkgs = pkgs: with pkgs; [
    bash
    coreutils
    findutils
    which
    file
    git
    gcc
    gnumake
    pkg-config
    openssl
    zlib
    cargo-ndk
    python3
    unzip
    zip
    zstd
    lz4
    cpio
  ];

  runScript = "bash";
}).env
