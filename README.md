# FPGA Arithmetic Lab

An FPGA arithmetic project comparing multiplier and divider architectures, with a matrix multiplication engine and a desktop GUI for the **Digilent ZYBO Rev B**. Verilog cores perform the arithmetic; a Cortex-A9 UART bridge connects the FPGA to a Python/Tkinter client.

**Author:** [Ransaramld (@ransara3)](https://github.com/ransara3)

## Desktop GUI

![FPGA Arithmetic Lab desktop GUI with multiply, divide and matrix multiplication tabs](docs/images/gui.png)

The GUI accepts decimal or hexadecimal inputs, displays live board switches and LEDs, and shows FPGA results and compute cycles. The screenshot shows the GUI rendered with mock test data and no FPGA connected; it is not a hardware measurement. [View the matrix interface](docs/images/gui-matrix.png).

**Workflow:** enter inputs → **Upload to FPGA** → press **BTN3** on the board → view results. Uploading arms a job; BTN3 starts the calculation. The client has no software arithmetic fallback.

## Arithmetic cores

| Core | Algorithm | Supported inputs | Normal compute cycles |
| --- | --- | --- | --- |
| `multiplier_shift_add` | Iterative shift-and-add | Unsigned 8/16/32/64/128-bit operands | N |
| `multiplier_radix4` | Radix-4 multiplication | Unsigned 8/16/32/64/128-bit operands | N / 2 |
| `divider_restoring` | Restoring division | Unsigned 8/16/32/64/128-bit operands | N |
| `divider_two_step` | Two restoring steps per cycle | Unsigned 8/16/32/64/128-bit operands | N / 2 |
| `matrix_multiplier` | Parallel column datapaths | 3×3, 5×5 or 7×7; unsigned 8-bit elements | 9 / 25 / 49 |

N is the selected scalar width. Cycle counts exclude human waiting time, serial transfers, and matrix loading/readout. Scalar hardware supports up to 256-bit products; division returns quotient, remainder and a divide-by-zero flag.

## Run the GUI

On Ubuntu, install Tkinter and create a Python environment from the repository root:

```bash
sudo apt install python3-tk python3-venv
python3 -m venv demo/.venv
demo/.venv/bin/pip install -r demo/requirements.txt
demo/.venv/bin/python demo/gui.py
```

The interface opens without hardware. Live calculations require a powered ZYBO Rev B, matching FPGA bitstream and firmware, and the board's USB-JTAG/UART connection. Click **Connect board** after loading firmware. The GUI discovers the Digilent UART automatically and requires protocol version 2.

If serial access is denied, add your Linux user to `dialout` and log out and back in:

```bash
sudo usermod -aG dialout "$USER"
```

## Build and load the ZYBO demo

The demo targets the original **ZYBO Rev B / xc7z010clg400-1**, using a 25 MHz PL clock. The included board preset is for the original ZYBO. Development used Vivado 2025.2; the default firmware flow uses GNU Arm GCC and Vivado XSDB without requiring Vitis.

With Vivado tools available on `PATH`, create the hardware project:

```bash
vivado -mode batch -source demo/scripts/create_vivado.tcl \
  -tclargs digilentinc.com:zybo:part0:2.0
vivado demo/build/vivado/demo_hw.xpr
```

Review the board preset, DDR/UART configuration and constraints. In the Vivado Tcl console, source `demo/scripts/build_bitstream.tcl` using its absolute path. This builds the hardware and exports `demo/build/demo.xsa`; inspect implementation timing and DRC results.

Install `gcc-arm-none-eabi` and `binutils-arm-none-eabi`, or use the included toolchain download script, then build and load:

```bash
bash demo/scripts/build_no_vitis.sh
xsdb demo/scripts/load_no_vitis.tcl
demo/.venv/bin/python demo/gui.py
```

The XSDB command resets and programs the connected board and loads the matching firmware. Close Vivado's Hardware Manager target and any serial terminal first. See the [hardware build guide](demo/BUILD.md), [firmware and loading guide](demo/NO_VITIS.md), and [current synchronized workflow](demo/SYNCHRONIZED_DEMO.md) for details. Paths in older notes refer to the original development machine; substitute your checkout and tool installation paths.

## Physical controls

| Control | Action |
| --- | --- |
| SW3…SW0 | Set a manual operand from 0 to 15 |
| BTN0 | Capture operand A |
| BTN1 | Capture operand B |
| BTN2 | Select manual multiply or divide |
| BTN3 | Run the armed GUI or manual job |

GUI uploads and manual inputs share the same RTL cores. Capturing a manual operand or changing the manual operation replaces a waiting GUI job. Larger operands and matrices are entered through the GUI.

For an 8-bit example, upload **13 × 11**, then press BTN3: both multiplier results should be **143**, with **8** and **4** compute cycles. For **13 ÷ 3**, expect quotient **4** and remainder **1**.

## Verification

Host firmware and Python tests:

```bash
bash demo/scripts/test_host.sh
```

With Vivado simulation tools on `PATH`, run the self-checking arithmetic and integration testbenches:

```bash
bash demo/scripts/test.sh
```

Additional loader, GUI and firmware-emulation checks are documented in [validation](demo/VALIDATION.md). Simulation and mock tests do not establish physical board operation.

## Performance analysis

The automated flow runs simulation, out-of-context synthesis, implementation and report extraction for the five cores:

```bash
python3 -m venv reports/.venv
reports/.venv/bin/pip install -r scripts/performance_requirements.txt
./run_analysis.sh --architecture all
```

See the [analysis guide](scripts/PERFORMANCE_ANALYSIS.md), [summary and timing results](reports/summary/analysis_summary.md), [plots](reports/summary/plots), and [curated timing/utilization reports](Timing_and_Utilization_Reports).

Standalone core analysis uses a 100 MHz target, separately from the 25 MHz board demo. The retained comparison reports setup timing violations for the two-step divider and matrix core at 100 MHz. Estimated Fmax and vectorless power are tool estimates; unconstrained external interface timing means these reports do not establish integrated board timing closure.

## Repository layout

| Path | Contents |
| --- | --- |
| [`rtl/`](rtl) | Five arithmetic cores |
| [`tb/`](tb) | Self-checking arithmetic testbenches |
| [`demo/`](demo) | GUI, AXI wrapper, physical controls, ARM firmware, board preset and tests |
| [`docs/architecture/`](docs/architecture) | Datapath/control documentation and diagrams |
| [`docs/waveforms/`](docs/waveforms) | Simulation waveform screenshots |
| [`scripts/`](scripts) | Performance analysis and result validation |
| [`reports/summary/`](reports/summary) | Retained CSV results, validation summary and plots |
| [`Timing_and_Utilization_Reports/`](Timing_and_Utilization_Reports) | Curated implementation reports |
| [`individual/`](individual) | Original Vivado project targeting Kintex-7 |

Generated builds, downloaded toolchains, virtual environments, caches and historical analysis work directories are excluded from version control. Rebuild them using the included scripts; references to historical `reports/runs/` paths in development notes identify local source runs.
