#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
mkdir -p "$root/demo/build/sim"
cd "$root/demo/build/sim"
xvlog "$root"/rtl/*.v "$root"/demo/rtl/*.v > compile.log 2>&1
xvlog --sv "$root"/demo/tb/*.sv >> compile.log 2>&1
for top in tb_multiplier tb_divider tb_matrix_multiplier tb_demo_axi tb_demo_board_calc; do
  if [[ "$top" != tb_demo_* ]]; then xvlog "$root/tb/$top.v" >> compile.log 2>&1; fi
  xelab --timescale 1ns/1ps "$top" -s "$top" > "$top.elab.log" 2>&1
  xsim "$top" -runall > "$top.log" 2>&1
  if rg -q 'FAIL|Fatal:|FATAL|ERROR:' "$top.log"; then cat "$top.log"; exit 1; fi
  rg 'PASS.*(all cases|tb_demo_)' "$top.log"
done
