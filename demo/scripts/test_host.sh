#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
cd "$root"
mkdir -p demo/build
cc -std=c11 -Wall -Wextra -Werror -I demo/tests/stubs demo/tests/test_firmware.c -o demo/build/test_firmware
./demo/build/test_firmware
python3 -m unittest discover -s demo/tests -p 'test_*.py'
python3 -m py_compile demo/gui.py demo/scripts/xsa_address.py
