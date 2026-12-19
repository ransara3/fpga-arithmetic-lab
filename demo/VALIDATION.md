# Validation performed (2026-12-10)

No hardware was programmed or tested. No board-specific bitstream, XSA, BSP or
ARM ELF was built during the initial board-independent implementation. The board has since been
identified by user markings as original ZYBO Rev B with xc7z010 reported over JTAG.
Original Digilent board files are now included locally; their XML, device and UART
routing were checked, but the board-specific project script has not been run.

| Check | Actual result |
|---|---|
| Existing `tb_multiplier` | PASS with Vivado 2025.2 xvlog/xelab/xsim |
| Existing `tb_divider` | PASS with the same simulator |
| Existing `tb_matrix_multiplier` | PASS with the same simulator |
| New `tb_demo_axi` | PASS: 13×11; 13/3; 128-bit divide by zero; high-bit 128-bit multiply/divide; 3/5/7 matrices; exact cycle registers; fast core finishes first; retained results; busy write/start protection; AW/W skew; B/R backpressure; strobes; invalid accesses/modes; reset |
| Out-of-context synthesis | PASS, `demo_axi`, xc7z010clg400-1; 7107 LUTs, 7134 registers, zero DSP/BRAM |
| Synthesis timing estimate | 25 MHz clock, WNS +27.853 ns; no routed timing claim. External AXI I/O timing is not constrained by this isolated check. OOC clock-source warning is expected without the final PS/BUFG placement. |
| Generic PS7/AXI block design | Inferred `s_axi`, applied AXI automation, assigned 4 KiB aperture, `validate_bd_design` passed. Generic PS settings are not suitable for programming a board. |
| Firmware host harness | PASS, C11 `-Wall -Wextra -Werror`; mocked BSP/UART/MMIO: full-width words, result serialization, matrix stride, mode/range/length errors, busy and completion timeout, oversize/partial-line recovery, following PING |
| Python tests | PASS, five headless unit tests: parsing/range, full-width response decoding, malformed/error responses, request framing/timeout, XSA address extraction and missing-address rejection |
| Python syntax | PASS, `gui.py`, `xsa_address.py` |
| GUI rendering / real serial | Not tested: Tkinter is absent on this host; install `python3-tk` |
| ARM firmware compile / debug launch | Not tested without the exported board platform/BSP |

Reproduce simulation and host checks from the project root:

```bash
bash demo/scripts/test.sh
bash demo/scripts/test_host.sh
mkdir -p demo/build/synthesis demo/build/bd_check_log
(cd demo/build/synthesis && vivado -mode batch -source ../../scripts/check_rtl.tcl)
(cd demo/build/bd_check_log && vivado -mode batch -source ../../scripts/check_bd.tcl)
```

Simulation logs are in `demo/build/sim/`; resource and synthesis timing reports
are `demo/build/rtl_utilization.txt` and `demo/build/rtl_timing.txt`. Generated
artifacts stay under `demo/build/` (ignored by `demo/.gitignore`). The test runner
supplies a default simulator timescale without altering existing RTL.

Before the live demo: create the original ZYBO project using its included preset,
review DDR/UART MIO, build and inspect final routed timing/DRC,
export XSA, generate the address header, choose the USB-connected UART's BSP
macro, build/load/run the ARM firmware manually, then follow the README checklist.

## Update: 2026-12-11, no-Vitis firmware path

The user generated the original ZYBO bitstream and exported XSA. The
freestanding ARM ELF now cross-compiles/links without Vitis or AMD BSP, and
passes full-ELF ARM emulation with mocked peripherals. Host tests also pass.
See [NO_VITIS.md](NO_VITIS.md) for files, commands, assumptions and limits.
The loader has only been checked offline; no live hardware claim is made.

## Update: 2026-12-16, physical switch/button calculator

The physical calculator extension passes its new RTL testbench, the updated AXI
concurrency test and all existing core testbenches. Synthesis and disposable
board-design validation pass. Updated utilization is 10342 LUTs/10930 registers
at 25 MHz; synthesis WNS is +27.853 ns. Pin assignments were checked against
the pinned original ZYBO XML. The new board-only loader has only been tested
offline with hardware calls mocked. The user must build the new bitstream and
verify the physical controls. Details: [BOARD_DEMO.md](BOARD_DEMO.md).

## Update: 2026-12-16, synchronized GUI and shared physical controls

The current design replaces separate manual scalar copies with the same five
cores used by AXI. GUI uploads arm jobs without starting; BTN3 starts every
operation, including matrices. BTN0/1 captures and BTN2 mode selection appear
in revision-checked UART snapshots and the GUI. Results, input echoes and LEDs
are all read from hardware registers.

Updated RTL integration/physical-I/O tests pass, as do original core tests,
host protocol/worker tests, actual ARM ELF emulation with mocked registers,
and real Tk rendering tests with test snapshots. Synthesis now uses 8466 LUTs
and 8641 registers, with +27.853 ns estimated WNS at 25 MHz. This is not final
routed timing or live hardware verification. Details and build steps:
[SYNCHRONIZED_DEMO.md](SYNCHRONIZED_DEMO.md).
