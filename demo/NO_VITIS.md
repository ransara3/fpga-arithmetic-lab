# Run the demo without Vitis

**Current button/upload workflow and required rebuild:**
[SYNCHRONIZED_DEMO.md](SYNCHRONIZED_DEMO.md). The new GUI requires PONG 2.

This is now the default workflow. It uses independent GNU Arm GCC to build a
freestanding Cortex-A9 ELF, and **Vivado's XSDB** to load it over the existing
USB/JTAG connection. There is no Vitis project, platform, BSP, compiler or IDE
requirement. Your existing RTL, bitstream and Python GUI are reused.

## Prepared files

- `firmware/main.c`: same bounded request parser and FPGA-register bridge,
  selected with `DEMO_NO_VITIS`. Number formatting no longer needs stdio.
- `firmware/baremetal/start.S`, `link.ld`: privileged ARM startup, vector table,
  BSS clearing, 64 KiB stack, linker entry at DDR `0x00100000`.
- `firmware/baremetal/platform.c/.h`: direct UART1 and global-timer access.
- `firmware/baremetal/runtime.c`, `string.h`: small freestanding string subset.
- `scripts/build_no_vitis.sh`: build only; never accesses hardware.
- `scripts/prepare_no_vitis.py`: extract bitstream, PS initialization Tcl,
  peripheral base and actual UART/PL/CPU clocks from the exported XSA.
- `scripts/load_no_vitis.tcl`: **user-run hardware loader**, described below.

The ARM compiler/binutils have already been downloaded and extracted locally to
`demo/build/toolchain/root/`. No sudo or system package installation was used.
For another Ubuntu machine, use `bash demo/scripts/fetch_arm_toolchain.sh`, or
install `gcc-arm-none-eabi` and `binutils-arm-none-eabi` with your package manager.
This firmware needs neither newlib nor C++ libraries.

For the new physical switch/button demonstration, see [BOARD_DEMO.md](BOARD_DEMO.md).
It requires an updated bitstream/XSA; its loader leaves both ARM cores halted.

## 1. Build (already completed here)

```bash
cd /home/ransara/Desktop/projects/DSD/Individual
bash demo/scripts/build_no_vitis.sh
```

Output: `demo/build/no_vitis/demo.elf`. The same folder contains `demo.bit`,
`ps7_init.tcl`, `baremetal_hw.h`, `hardware.json`, disassembly and linker map.
All hardware inputs come from `demo/build/demo.xsa`, including the bitstream.
The ELF has no unresolved symbols. This build uses GCC 13.2.1 and Cortex-A9
ARM instructions with soft-float ABI, without Vitis/BSP or libc.

Current exported values: AXI base `0x40000000`, UART1 `0xe0001000`, UART reference
100 MHz, CPU 650 MHz, global timer 325 MHz, PL 25 MHz. The extractor validates
UART1 MIO48/49 and sufficient DDR for the linker region. If the XSA changes,
rebuild before loading; keep its bitstream, PS initialization and ELF together.

## 2. Manually load the board

Keep the board powered and connected through its USB-JTAG/UART cable. Use JTAG
boot mode according to the original ZYBO Rev B jumper markings/manual. In Vivado
Hardware Manager, **Close Target** to release its JTAG connection; leave the
hardware server running on `localhost:3121`. Close any serial terminal.

Run this command yourself:

```bash
cd /home/ransara/Desktop/projects/DSD/Individual
/home/ransara/2025.2/Vivado/bin/xsdb demo/scripts/load_no_vitis.tcl
```

**This command resets the Zynq, programs the saved bitstream into volatile PL,
loads the XSA memory map into XSDB, initializes the PS/DDR using the matching
exported `ps7_init.tcl`, checks the
wrapper identification register, downloads the ELF, and runs CPU0.** It does not
write flash or SD. It requires exactly one matching APU/CPU0; multiple matches
cause target selection to fail. Connect only this demo board for this procedure.

This firmware is intended for this fresh-system-reset launch with CPU1 unused,
interrupts disabled, and MMU/data/instruction caches disabled. It is not a Linux
application and is not intended to be loaded over an already running OS. The
initialization script configures the board clocks, DDR and MIO; the custom
firmware does not reproduce DDR training or board pin configuration itself.

If XSDB cannot connect, start Vivado's `hw_server` in another terminal and retry:

```bash
/home/ransara/2025.2/Vivado/bin/hw_server
```

If the script reports a target-selection, initialization or identification error,
stop and inspect that output before opening the GUI. The script is based on
[AMD's XSDB standalone load sequence](https://docs.amd.com/r/2025.2-English/ug1725-xsdb-reference-guide/Running-an-Application-in-Non-Interactive-Mode).

## 3. Open the GUI

```bash
demo/.venv/bin/python demo/gui.py
```

Click Connect and require **PONG**. The GUI finds the original ZYBO's UART
channel automatically using `/dev/serial/by-id/usb-Digilent_*if01-port0`, so USB
port numbering can change without requiring user selection. It leaves the JTAG
channel alone and shows an error if the board is missing or multiple matching
boards are attached. Then use the first-demo checklist in [README.md](README.md).
The serial protocol and FPGA results are unchanged.

After power-off, repeat **load** and open the GUI. Rebuild firmware only when its
source/XSA changes. Regenerate the FPGA bitstream only when hardware changes.

## Validation and limits (2026-12-11)

- Cross-compiled and linked the real ARM ELF with `-Wall -Wextra -Werror`.
- Ran the ELF in Unicorn's Cortex-A9 emulator, including its real startup,
  freestanding runtime and hardware driver, with **mocked UART/timer/AXI**.
  PING, UART divisor selection, 128/256-bit word preservation, multiply/divide
  response formatting, all matrix sizes, malformed/oversized line recovery,
  and completion timeout passed. AXI result fixtures were preloaded; this
  emulator does not calculate or verify FPGA arithmetic.
- Existing host firmware, GUI and address-extraction tests still pass.
- Offline loader test checks command order with all hardware commands mocked.
- No FPGA RTL was changed for this switch. The earlier RTL simulations still
  apply. The user reports successful bitstream generation and its XSA exists.
- **I have not run the loader, programmed the board, or verified live serial.**

Reproduce the checks:

```bash
bash demo/scripts/build_no_vitis.sh
bash demo/scripts/test_host.sh
tclsh demo/tests/test_load_script.tcl
# Optional emulation dependencies; separate from GUI/runtime dependencies:
demo/.venv/bin/pip install --target demo/build/test_deps unicorn==2.1.4 pyelftools==0.33
python3 demo/tests/emulate_firmware.py
```

UART register definitions and baud-divisor equation follow
[UG585 UART clocking](https://docs.amd.com/r/en-US/ug585-zynq-7000-SoC-TRM/Baud-Rate-Generator).
The architectural global timer runs at half the exported CPU frequency; see
[UG585 timer clocking](https://docs.amd.com/r/en-US/ug585-zynq-7000-SoC-TRM/Introduction?contentId=2Ilh3ZGEcOptlhwX4Eqrhw).

### XSDB blocked-PL-address error

If the debugger reports that PL AXI slave access is blocked because an address
has not been added to the memory map, the loader must call `loadhw demo.xsa`
before `mrd`. The current loader does this after FPGA programming. This imports
the exported peripheral map; it does not disable the debugger's access checks.
The offline loader test now rejects register reads before the map is loaded.
