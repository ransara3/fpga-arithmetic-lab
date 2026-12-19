# Live ZYBO arithmetic demonstration

**Current workflow:** enter inputs in the GUI → **Upload to FPGA** → press
**BTN3 on the board** → results appear automatically. Captures made through
switches/buttons also update the GUI inputs and results. Both input methods use
the same original RTL core instances. There is no software result fallback.

Full instructions: [SYNCHRONIZED_DEMO.md](SYNCHRONIZED_DEMO.md).

## Build and run this update

Open `demo/build/vivado/demo_hw.xpr`. In Vivado Tcl:

```tcl
source /home/ransara/Desktop/projects/DSD/Individual/demo/scripts/enable_board_controls.tcl
source /home/ransara/Desktop/projects/DSD/Individual/demo/scripts/build_bitstream.tcl
```

After the new bitstream/XSA finishes, close the Hardware Manager target and run:

```bash
cd /home/ransara/Desktop/projects/DSD/Individual
bash demo/scripts/build_no_vitis.sh
/home/ransara/2025.2/Vivado/bin/xsdb demo/scripts/load_no_vitis.tcl
demo/.venv/bin/python demo/gui.py
```

Click **Connect board**. It automatically finds the ZYBO and requires **PONG 2**.
The new GUI needs the new bitstream **and** firmware; restart any older GUI.

| Board control | Action |
|---|---|
| SW3..SW0 | Manual operand 0..15 |
| BTN0 | Capture A and update GUI |
| BTN1 | Capture B and update GUI |
| BTN2 | Select manual multiply/divide (no calculation yet) |
| BTN3 | Run the armed GUI or switch job |

Matrix jobs and all scalar widths use Upload, then BTN3. Switch captures select
8-bit scalar mode. Capturing a switch operand or selecting a manual operation
replaces a waiting GUI job. Human waiting time is excluded from compute time.

## Board, files and tests

Verified original **ZYBO Rev B**, xc7z010. Pin constraints come from the included
original Digilent board files; see [boards/README.md](boards/README.md).
Existing root RTL/testbenches and the original Kintex-7 XPR remain preserved.

- `rtl/demo_axi.v`: shared arithmetic/register/control interface.
- `rtl/demo_board_calc.v`, `rtl/demo_debounce.v`: synchronized physical I/O.
- `firmware/main.c`, `firmware/baremetal/`: UART bridge, freestanding ARM startup/drivers.
- `gui.py`, `requirements.txt`: single-file Tkinter/pyserial client.
- `scripts/`: hardware update/build, independent ARM build and manual loaders.
- `tb/`, `tests/`: RTL, host, ARM-emulation and real-Tk smoke tests.

```bash
bash demo/scripts/test.sh
bash demo/scripts/test_host.sh
python3 demo/tests/emulate_firmware.py  # optional Unicorn/pyelftools test deps
```

[Register map/protocol](INTERFACE.md) · [No-Vitis toolchain](NO_VITIS.md) ·
[Physical FPGA proof](PROVE_FPGA.md) · [Validation history](VALIDATION.md)

For dependencies on a fresh Ubuntu machine:

```bash
sudo apt install python3-tk python3-venv
python3 -m venv demo/.venv
demo/.venv/bin/pip install -r demo/requirements.txt
```

The updated RTL, host tests, ARM emulation and Tk smoke tests pass. No board was
programmed by the assistant; physical operation requires your new build/load.
