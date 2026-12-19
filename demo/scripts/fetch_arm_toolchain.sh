#!/usr/bin/env bash
# Ubuntu/Debian package download/extraction, local to demo/build; no sudo needed.
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
mkdir -p "$root/demo/build/toolchain/debs" "$root/demo/build/toolchain/root"
cd "$root/demo/build/toolchain/debs"
apt-get download gcc-arm-none-eabi binutils-arm-none-eabi
for package in ./*.deb; do dpkg-deb -x "$package" "$root/demo/build/toolchain/root"; done
"$root/demo/build/toolchain/root/usr/bin/arm-none-eabi-gcc" --version
