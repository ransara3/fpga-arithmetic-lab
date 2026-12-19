#!/usr/bin/env bash
# Build only. Never connects to or programs hardware.
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
build="$root/demo/build/no_vitis"
toolchain="$root/demo/build/toolchain/root/usr/bin"
if command -v arm-none-eabi-gcc >/dev/null 2>&1; then
  compiler=$(command -v arm-none-eabi-gcc)
else
  compiler="$toolchain/arm-none-eabi-gcc"
fi
if [[ ! -x "$compiler" ]]; then
  echo 'ARM compiler missing. Install gcc-arm-none-eabi and binutils-arm-none-eabi, or run demo/scripts/fetch_arm_toolchain.sh.' >&2
  exit 1
fi
compiler_bin=$(dirname "$compiler")
export PATH="$compiler_bin:$PATH"
mkdir -p "$build"
python3 "$root/demo/scripts/prepare_no_vitis.py" "$root/demo/build/demo.xsa" "$build"
"$compiler" -mcpu=cortex-a9 -marm -mfloat-abi=soft -O2 -g \
 -std=c11 -Wall -Wextra -Werror -ffreestanding -fno-builtin \
 -fno-stack-protector -ffunction-sections -fdata-sections -fno-unwind-tables \
 -DDEMO_NO_VITIS -I "$build" -I "$root/demo/firmware/baremetal" \
 -nostdlib -nostartfiles \
 "$root/demo/firmware/baremetal/start.S" "$root/demo/firmware/main.c" \
 "$root/demo/firmware/baremetal/platform.c" "$root/demo/firmware/baremetal/runtime.c" \
 -T "$root/demo/firmware/baremetal/link.ld" \
 -Wl,--gc-sections,-Map="$build/demo.map",--build-id=none \
 -Wl,--no-warn-rwx-segments,-z,noexecstack -lgcc -o "$build/demo.elf"
"$compiler_bin/arm-none-eabi-size" "$build/demo.elf"
"$compiler_bin/arm-none-eabi-readelf" -h "$build/demo.elf" > "$build/elf_header.txt"
"$compiler_bin/arm-none-eabi-objdump" -d "$build/demo.elf" > "$build/demo.disassembly.txt"
undefined=$("$compiler_bin/arm-none-eabi-nm" -u "$build/demo.elf")
if [[ -n "$undefined" ]]; then echo "Unresolved symbols: $undefined" >&2;exit 1;fi
echo "Built $build/demo.elf (no Vitis/BSP dependencies; hardware NOT programmed)"
