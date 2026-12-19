# Confirm that the displayed arithmetic comes from physical FPGA logic

Use two forms of evidence together: the GUI/firmware source path, and an
independent test of the physical FPGA while the ARM firmware is halted.

The current GUI uploads/arms a job and **BTN3 starts the shared cores in RTL**.
Switch captures and GUI inputs now use those same arithmetic instances; see
[SYNCHRONIZED_DEMO.md](SYNCHRONIZED_DEMO.md) for the current button mapping.
The diagnostic register test below remains valid and uses immediate START only
for its independent proof while processors are halted.

## Trace the displayed answer

The live path is:

```text
GUI inputs → USB UART → ARM firmware → AXI input/start registers
                                           ↓
                                  original Verilog cores
                                           ↓
GUI display ← USB UART ← ARM firmware ← AXI result/cycle registers
```

- `gui.py`: `exchange()` sends requests and reads serial; `decode()` parses the
  returned product/quotient/remainder/matrix tokens. `show_state()` displays the returned snapshots. Python calculates input validation and time conversion, not answers.
- `firmware/main.c`: `handle()` stages/arms GUI uploads; BTN3 in RTL starts them.
  `state_response()` reads revision-checked register snapshots and serializes
  their operands/results. Legacy diagnostic commands can write START and
  call `result()`. `result()` reads each word using `rd()`, which accesses
  the AXI peripheral, and formats those words as hex. Matrix output follows
  the same readback path. CPU arithmetic for addresses, formatting and timeout
  bookkeeping is separate from the requested arithmetic results.
- `rtl/demo_axi.v`: instantiates all five original modules and captures each
  scalar core's actual result on its done pulse. Matrix reads expose the original
  matrix core's retained C entries. The AXI read decoder returns these results.

**PONG alone proves communication with the ARM firmware, not FPGA arithmetic.**
Likewise, disconnecting the cable and receiving an error proves live hardware
communication is needed, but does not by itself locate the arithmetic in PL.

## Physical test with both ARM cores halted

Prepare the board normally with `load_no_vitis.tcl`, then disconnect the GUI
using its Disconnect button. Leave the board powered and USB connected, with
Vivado's JTAG target closed so XSDB can use the cable.

Run this test yourself from the project root:

```bash
/home/ransara/2025.2/Vivado/bin/xsdb demo/scripts/verify_fpga_compute.tcl
```

It:

1. Records each ARM core's current run state and halts any running core.
2. Loads the exported XSA memory map into the debugger and verifies the
   wrapper identification register.
3. Asserts that both cores remain halted, then writes fresh inputs and START
   directly through debugger register accesses.
4. Reads back fresh results and completion/cycle registers for these tests:

   | Test | Result read from FPGA registers | Compute cycles |
   |---|---|---|
   | 13 × 11 | 143 from both multipliers | 8 / 4 |
   | 17 × 9 | 153 from both multipliers | 8 / 4 |
   | 13 ÷ 3 | quotient 4, remainder 1 from both dividers | 8 / 4 |
   | Example 3×3 | 30 24 18; 84 69 54; 138 114 90 | 9 |

5. Checks that both ARM cores are still halted, then restores their original
   run states, including on a failed arithmetic/identification check.

The existing PL clock continues while the processors are debug-halted. The
ARM firmware and GUI do not execute the test computations. Debugger reads and
writes move inputs/results through the AXI interface; the new results must be
produced by the loaded FPGA circuit. This demonstrates PL computation
independently of the firmware. The source trace above connects those same
register outputs to the values the GUI displays.

The script does not reset/program the FPGA, load new firmware, or modify RTL.
It overwrites the peripheral's current inputs/results with the test cases, so
finish any pending GUI request and disconnect before running it.

If the test succeeds, save/screenshot the terminal output. Reconnect the GUI,
repeat 13 × 11 and 13 ÷ 3, and show the matching results/cycle counts. An examiner
can also supply fresh inputs through the GUI.

Suggested explanation: “These results were read from the FPGA registers while
both ARM cores were halted. The GUI uses the same registers through a small
serial bridge, so the processor handles communication and the Verilog performs
the arithmetic.”

## What has been checked here

The source path has been inspected. `tests/test_verify_fpga.tcl` checks the test
script offline, with all debugger/peripheral operations mocked: it requires
both CPUs halted for register access, checks matrix addressing and checks
original run-state restoration, including after bad identification.

**The physical test has not been run by the assistant.** Its physical success
can only be claimed after you run it on the connected board and it passes.
No FPGA build or firmware rebuild is required for this test.
