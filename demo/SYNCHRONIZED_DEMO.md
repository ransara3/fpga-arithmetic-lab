# Upload inputs, press BTN3, and synchronize the GUI with the board

This is the current workflow. GUI uploads and physical switch inputs now use
**the same multiplier, divider and matrix core instances**. The GUI displays
captured hardware inputs and results by polling snapshots from the firmware.
There is no software arithmetic fallback.

## Button mapping

| Control | Current function |
|---|---|
| SW3..SW0 | Four-bit input 0..15; weights 8,4,2,1 |
| BTN0 | Capture switches as manual operand A |
| BTN1 | Capture switches as manual operand B |
| BTN2 | Toggle manual multiply/divide, **without starting** |
| BTN3 | Start the armed calculation, from either GUI or switches |

Manual operation defaults to multiply after reset. BTN2 shows 0 on LEDs for
multiply or 1 for divide until another capture/calculation. Its current selection
also appears in the GUI's live-board panel. GUI uploads select their own operation
and width/size; BTN2 is only needed when preparing a manual switch calculation.

Capturing a switch operand or pressing BTN2 replaces a pending GUI upload with a
manual, 8-bit scalar job. This is reflected in the GUI. Inputs/control presses
are ignored during computation. During upload, BEGIN locks physical controls so
incomplete operands or partially loaded matrices cannot be started.

## 1. Rebuild hardware and firmware (required for this update)

Open the existing `demo/build/vivado/demo_hw.xpr`. In Vivado Tcl:

```tcl
source /home/ransara/Desktop/projects/DSD/Individual/demo/scripts/enable_board_controls.tcl
source /home/ransara/Desktop/projects/DSD/Individual/demo/scripts/build_bitstream.tcl
```

Wait for successful bitstream generation and XSA export. Then in an Ubuntu terminal:

```bash
cd /home/ransara/Desktop/projects/DSD/Individual
bash demo/scripts/build_no_vitis.sh
/home/ransara/2025.2/Vivado/bin/xsdb demo/scripts/load_no_vitis.tcl
demo/.venv/bin/python demo/gui.py
```

Close Vivado's Hardware Manager target before running XSDB so it can use JTAG.
The bridge firmware must run for GUI synchronization. Close/restart any old GUI
process. Click **Connect board**. The new handshake is **PONG 2**; the GUI rejects
old firmware, and new firmware rejects an old FPGA image (capability ID must be
`0x42544E33`). No Vitis is used.

Only the build and tests were run by the assistant. You must generate/load the
new bitstream and verify physical operation yourself.

## 2. Calculate using GUI inputs

1. Choose Multiply, Divide or Matrix multiply.
2. Choose the width/size, then enter values or use Load example/Random inputs.
3. Click **Upload to FPGA**. This transfers inputs and arms a complete job.
   **It does not start arithmetic.**
4. Wait for “Inputs ready / press BTN3”. Press and release **BTN3 on the board**.
5. The hardware starts the selected core(s). Results and compute cycles appear
   automatically in the GUI after completion.

All scalar widths (8/16/32/64/128), both implementations, and all matrix sizes
(3/5/7) follow this same sequence. The matrix inputs are loaded before ARM and
are read back into the GUI along with every result element.

Waiting for a human button press has no calculation timeout. The firmware's
one-second compute timeout applies only while hardware is active, not while
armed. Serial requests still have bounded timeouts.

**Cancel waiting job** disarms a job before BTN3. The uploaded tab's inputs are
locked while waiting/running to keep the displayed inputs consistent with the
hardware job; cancel or finish it before changing/replacing that upload.

## 3. Calculate using switches and watch the GUI

Keep the GUI connected and the firmware running:

1. For 13×11, set switches to **1101**, press/release **BTN0**. The GUI updates A.
2. Set **1011**, press/release **BTN1**. The GUI updates B.
3. Confirm the manual operation is multiply. Use BTN2 to toggle if needed.
4. Press/release **BTN3**. Both products should become **143** with **8/4 cycles**.
5. For 13÷3, capture A=13 and B=3, select divide with BTN2, then press BTN3.
   The GUI switches to Divide and shows quotient **4**, remainder **1**, **8/4 cycles**.

The switch indicators show live SW3..SW0 values; captured A/B change only when
BTN0/BTN1 is pressed. Moving switches to browse LED pages does not change the
captured operands or erase a user editing the next GUI job. Manual inputs remain
0..15; enter larger scalar values and matrices through the GUI.

A job is consumed by BTN3. To run another job, capture/select manual inputs again
or upload another GUI job. A button held down does not repeatedly run a job.
If BTN3 is held during upload, release it and press again after upload completes.

## 4. Read the LEDs

Read **LD3 LD2 LD1 LD0** as bits with weights 8,4,2,1. After completion, set SW3=0
and select a page with SW1/SW0 (SW2 is unused for paging):

| SW3..SW0 | Multiply | Divide |
|---|---|---|
| 0000 | Baseline product bits 3:0 | Baseline quotient bits 3:0 |
| 0001 | Baseline product bits 7:4 | Baseline remainder bits 3:0 |
| 0010 | Fast product bits 3:0 | Fast quotient bits 3:0 |
| 0011 | Fast product bits 7:4 | Fast remainder bits 3:0 |

For 143, low page is **1111**, high page is **1000** → **0x8F = 143**.
For large GUI values, these are only the lowest displayed portions; the GUI
retains all 128 operand bits and all 256 product bits.

Set SW3=1 for scalar status: **LD0 baseline done, LD1 fast done, LD2 full answers
agree, LD3 divide by zero**. Normal matching completion is 0111; divide-by-zero
completion is 1111. For division, agreement includes quotient, remainder and zero
flags. For matrix completion, LD0 lights; the full matrix is in the GUI.

The GUI's LED indicators mirror these actual output bits; they are not generated
from a separate Python calculation.

## 5. Demonstrate independence from ARM calculation

For a physical-only demonstration, prepare the new bitstream package, then run:

```bash
/home/ransara/2025.2/Vivado/bin/xsdb demo/scripts/load_board_controls.tcl
```

It initializes the PL clock then leaves both ARM cores halted, without downloading
an application ELF. The new button mapping above still works, using the same
arithmetic instances that serve the GUI. GUI synchronization is unavailable in
this mode because the serial bridge is halted. To restore GUI updates, run
`load_no_vitis.tcl` and reconnect. The existing `verify_fpga_compute.tcl` direct
register proof test remains available as a diagnostic.

## Validation performed (2026-12-16)

- Original multiplier/divider/matrix RTL and root testbenches preserved.
- All existing arithmetic testbenches pass.
- AXI integration simulation checks: uploaded jobs wait for BTN3; both scalar
  implementations and matrices start on BTN3; all operand/result bits survive;
  switch captures/mode changes are readable; upload locking; early/held presses;
  cancel; unchanged AXI channel skew/backpressure and busy protection.
- Physical-I/O simulation covers debounce, one pulse per held button, LED result
  pages, mismatch/zero/matrix status and reset.
- Host firmware and client tests cover protocol v2, captured-input snapshots,
  uploads that never write START, single serial ownership, errors and timeouts.
- Actual freestanding ARM ELF cross-compiles without Vitis/BSP and passes Unicorn
  execution with mocked peripherals, including all 7×7 input/result readback.
- Real Tk widgets were rendered under a virtual display using test snapshots;
  live input reflection, waiting locks, result formatting, preserving edits and
  7×7 layouts pass. Screenshots under `demo/build/gui_*_preview.png` use **mock
  data** and are not hardware evidence.
- Out-of-context synthesis: **8466 LUTs (48.10%)**, **8641 registers (24.55%)**,
  no DSP/BRAM. Synthesis WNS at 25 MHz is **+27.853 ns**. Final routed timing and
  board behavior still require your implementation/programming run.

Current code: `rtl/demo_axi.v`, `rtl/demo_board_calc.v`, `firmware/main.c`,
`gui.py`. The obsolete separate physical datapaths were replaced by shared core
control; `rtl/demo_debounce.v` and verified board pin constraints remain in use.
