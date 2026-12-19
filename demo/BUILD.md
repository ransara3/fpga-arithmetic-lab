# Live laptop → Zynq → existing RTL demo

**Current workflow:** [NO_VITIS.md](NO_VITIS.md) builds/loads firmware without
Vitis. The Vitis instructions below remain an optional alternative.

Everything added is under `demo/`. Existing `rtl/`, `tb/`, and
`individual/individual.xpr` are preserved. No board was programmed.

## Board identification

You identified the board as **ZYBO Rev B**, and Vivado Hardware Manager reports
**xc7z010**. Digilent's [Rev B manual](https://digilent.com/reference/_media/zybo:zybo_rm.pdf)
identifies the original ZYBO's xc7z010clg400-1 and USB bridge on PS UART1,
MIO48 (RX) / MIO49 (TX), 115200 baud, 8N1. Use the **USB-JTAG/UART** connector
J11, not USB OTG. No external UART adapter is needed.

The original Digilent ZYBO board files are included under `boards/zybo/B.4`;
see [provenance](boards/README.md). The script loads them locally as
`digilentinc.com:zybo:part0:2.0`. B.4 is the upstream preset directory name;
these are original ZYBO files, not Zybo Z7 files.

The existing XPR targets **xc7k70tfbv676-1**, no board preset, with `tb_divider`
as synthesis top. Leave it intact and use the separate demo project below.

## Files

- `rtl/demo_axi.v`: synthesizable AXI4-Lite wrapper around all five existing cores.
- `tb/tb_demo_axi.sv`: self-checking AXI and arithmetic integration test.
- `firmware/main.c`, `firmware/demo_hw.h`: standalone Cortex-A9 serial bridge.
- `gui.py`, `requirements.txt`: single-file Tkinter/pyserial desktop client.
- `scripts/create_vivado.tcl`, `scripts/build_bitstream.tcl`: hardware setup/export.
- `scripts/xsa_address.py`: generate firmware address header from exported XSA.
- `scripts/test.sh`, `scripts/test_host.sh`: simulation and host tests.
- `scripts/check_rtl.tcl`, `scripts/check_bd.tcl`: board-independent synthesis and
  generic PS7 integration checks. **Their generic designs are not board builds.**
- `tests/`: mocked BSP/MMIO firmware tests and headless Python tests.
- [INTERFACE.md](INTERFACE.md): register map, protocol, timing, and RTL inspection.
- [VALIDATION.md](VALIDATION.md): actual checks and remaining limits.

## Vivado 2025.2: create hardware

From the project root, with Vivado tools on PATH:

```bash
source /home/ransara/2025.2/Vivado/settings64.sh
bash demo/scripts/test.sh
```

The matching original ZYBO board files are already included locally.
Run the following commands to create and open the separate demo project:

```bash
vivado -mode batch -source demo/scripts/create_vivado.tcl -tclargs digilentinc.com:zybo:part0:2.0
vivado demo/build/vivado/demo_hw.xpr
```

The script creates a separate project, applies the supplied board's PS preset,
connects PS7 GP0 through AXI automation, connects clock/reset, assigns a 4 KiB
register aperture, and validates the block design. **Before implementation**, open
`system.bd`, inspect PS7 DDR/MIO and UART settings against the matching manual,
and confirm the onboard USB bridge's PS UART is enabled. Enable it on the exact
verified MIO pins if the preset omitted it. No PL UART or external PL pins are used.

The demo uses **FCLK_CLK0 = 25 MHz** for PS GP0, AXI interconnect and all cores.
Review the address editor and validate the BD again after any changes. From
Vivado's Tcl console in this project:

```tcl
source demo/scripts/build_bitstream.tcl
```

Use an absolute path if Vivado's working directory differs from the project root.
This runs implementation/bitstream generation and exports
`demo/build/demo.xsa` including the bitstream. Inspect implementation timing/DRC;
do not use a design with timing violations. This script does not program hardware.

## Vitis 2025.2: build and run firmware manually

1. Open Vitis Unified IDE. Create a **Platform component from XSA**, selecting
   `demo/build/demo.xsa`, processor `ps7_cortexa9_0`, OS `standalone`, and the
   supported 32-bit ARM GCC toolchain. Build the platform/BSP. Use the verified
   USB-connected PS UART for BSP stdin/stdout. This source uses the 2025.2 SDT
   BSP API (`XUartPs_LookupConfig` takes the UART **base address**).
2. Create an **Application component** using this platform's standalone domain
   and an empty C application. Copy `firmware/main.c` and `firmware/demo_hw.h`
   into its `src/`; remove any template `main.c`.
3. Generate the register address header directly from that same XSA, then copy it
   into the application's `src/` too:

   ```bash
   python3 demo/scripts/xsa_address.py demo/build/demo.xsa demo/build/demo_address.h
   ```

   The extractor requires one `demo_axi_0` memory range and stops if missing or
   ambiguous. If your export uses a different metadata layout, inspect the Vitis
   platform memory map / generated `xparameters.h` and create `demo_address.h`
   with `#define DEMO_BASEADDR` equal to that exported address. Never guess it.
4. `demo_hw.h` automatically selects the generated BSP base-address macro for
   the original board's **UART1 (0xe0001000)**, checking SDT indices by address.
   It stops with a compiler error if UART1 is missing from the platform.
   Leave `DEMO_CLOCK_HZ` at `25000000u`; if changing the actual PL clock, change
   this value and the wrapper clock-interface metadata together and rebuild.

5. Build the application. In Vitis create a hardware debug/run launch targeting
   Cortex-A9 #0 and your board's USB/JTAG connection. Enable FPGA programming
   with this XSA's bitstream and PS initialization using its generated
   `ps7_init.tcl` (or the generated FSBL). Load the ELF into DDR and resume at
   `main`. DDR initialization must occur before loading the ELF. Set the board's
   boot-mode jumpers to JTAG using its matching manual. These are manual steps.
6. Close any Vitis serial terminal before connecting the GUI. JTAG can remain
   attached while the same cable's independent UART channel serves the GUI.

AMD's 2025.2 instructions:
[Platform from XSA](https://docs.amd.com/r/2025.2-English/ug1400-vitis-embedded/Creating-a-Platform-Component-from-XSA),
[Application component](https://docs.amd.com/r/2025.2-English/ug1400-vitis-embedded/Creating-an-Application-Component).

## Ubuntu GUI

```bash
sudo apt install python3-tk python3-venv
python3 -m venv demo/.venv
demo/.venv/bin/pip install -r demo/requirements.txt
demo/.venv/bin/python demo/gui.py
```

The launch file is also usable directly as `python3 demo/gui.py` when Tkinter and
pyserial are installed for that interpreter. If Linux denies serial access,
add your user to `dialout` (`sudo usermod -aG dialout "$USER"`), then log out/in.
Click Connect and require **PONG**. The GUI automatically detects the original
ZYBO's UART channel using Ubuntu's stable Digilent USB identifier. The GUI gets the configured clock from
firmware. It runs serial I/O on one worker thread, permits one request at a time,
and reports disconnects/timeouts without substituting a software calculation.

## First demonstration

1. Connect the USB-JTAG/UART cable, power the board, manually load the matching
   bitstream and ELF, and run the firmware. GUI Connect must show PONG.
2. Multiply: 8 bits, `13`, `11` → both FPGA products **143**; cycles **8**, **4**.
3. Divide: 8 bits, `13`, `3` → both quotients **4**, remainders **1**;
   cycles **8**, **4**, divide-by-zero false.
4. Matrix: choose 3, Load Example. It loads
   `A=[[1,2,3],[4,5,6],[7,8,9]]`, `B=[[9,8,7],[6,5,4],[3,2,1]]`.
   FPGA result must be `[[30,24,18],[84,69,54],[138,114,90]]`, **9** compute cycles.
5. At 25 MHz, 8/4/9 compute cycles mean **0.320/0.160/0.360 µs**.
   USB request/response time is shown separately and will be much longer.
