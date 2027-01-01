#!/usr/bin/env bash
# Build Skyward Recovery for HONOR WIN (AAP-AN00 / HNAAP).
#
# Required inputs (pass via environment variables):
#   SKYWARD_DIR     Path to kirklin/skyward checkout with patches/skyward-hnaap.patch applied
#   STOCK_RECOVERY  Path to your device's stock recovery.img (for header, partition size & vbmeta)
#   OFOX_IMAGE      Path to the Android 16 OrangeFox recovery base image
#   FONT_FILE       Path to a CJK TTF font (e.g. HYQiHei-55J.ttf extracted from stock recovery)
#   OUT_IMAGE       Output image path (default: ./skyward-hnaap.img)
#
# Toolchain requirements:
#   - Rust toolchain with aarch64-linux-android target and cargo-ndk
#   - ANDROID_NDK_HOME (or ANDROID_NDK_ROOT) pointing to Android NDK r29+
#   - lz4, python3, pkg-config, openssl (or use the provided shell.nix)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKYWARD_DIR="${SKYWARD_DIR:?Set SKYWARD_DIR to the patched skyward source directory}"
STOCK_RECOVERY="${STOCK_RECOVERY:?Set STOCK_RECOVERY to your stock recovery.img}"
OFOX_IMAGE="${OFOX_IMAGE:?Set OFOX_IMAGE to the OrangeFox base recovery image}"
FONT_FILE="${FONT_FILE:?Set FONT_FILE to a CJK .ttf font file}"
OUT_IMAGE="${OUT_IMAGE:-$(pwd)/skyward-hnaap.img}"
WORK_RAMDISK="${WORK_RAMDISK:-$(mktemp --suffix=-ofox-ramdisk.lz4)}"

trap 'rm -f "$WORK_RAMDISK"' EXIT

cd "$SKYWARD_DIR"

# 1. Host packer
cargo build --release -p skyward-pack

# 2. Device binaries (arm64-v8a / Android API 30+)
cargo ndk -t arm64-v8a --platform 30 build --release -p skyward
RUSTFLAGS="-C target-feature=+crt-static" cargo ndk -t arm64-v8a --platform 30 \
  build --release -p skyward-system-init --target-dir target/system-init

# 3. Prepare trimmed ramdisk base from OrangeFox image
python3 "$SCRIPT_DIR/prepare-ofox-base.py" "$OFOX_IMAGE" "$WORK_RAMDISK"

# 4. Pack final 64 MiB recovery image with grafted stock vbmeta/footer
SKYWARD_RAMDISK_LZ4="$WORK_RAMDISK" \
SKYWARD_SKIP_MTP_RC=1 \
SKYWARD_GRAFT_STOCK_VBMETA=1 \
./target/release/skyward-pack recovery \
  --stock "$STOCK_RECOVERY" \
  --binary target/aarch64-linux-android/release/skyward \
  --system-init target/system-init/aarch64-linux-android/release/system-init \
  --config devices/hnaap.toml \
  --font "$FONT_FILE" \
  --mono resources/fonts/KirkMono-Regular.ttf \
  --mono-license resources/fonts/KirkMono-OFL.txt \
  --out "$OUT_IMAGE"

sha256sum "$OUT_IMAGE"
ls -lh "$OUT_IMAGE"
