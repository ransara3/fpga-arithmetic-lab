#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
vivado_bin=${VIVADO:-}
if [[ -z "$vivado_bin" ]]; then vivado_bin=$(command -v vivado || true); fi
if [[ -z "$vivado_bin" ]]; then
  for candidate in "$HOME"/2025.2/Vivado/bin/vivado /tools/Xilinx/2025.2/Vivado/bin/vivado /opt/Xilinx/2025.2/Vivado/bin/vivado; do
    if [[ -x "$candidate" ]]; then vivado_bin=$candidate; break; fi
  done
fi
if [[ ! -x "$vivado_bin" ]]; then echo 'Vivado not found; set VIVADO to its executable.' >&2; exit 2; fi
export MPLCONFIGDIR="$root/reports/.matplotlib"
export PATH="$(dirname "$vivado_bin"):$PATH"
python_bin=${PYTHON:-python3}
if [[ -z "${PYTHON:-}" && -x "$root/reports/.venv/bin/python" ]]; then python_bin="$root/reports/.venv/bin/python"; fi
exec "$python_bin" "$root/scripts/analysis_driver.py" --vivado "$vivado_bin" "$@"
