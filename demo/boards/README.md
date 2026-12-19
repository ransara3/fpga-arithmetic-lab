# Original Digilent ZYBO board files

Vendored without modification from Digilent/vivado-boards, commit `d8d43ed9f3f7e367ee3de82782ed601d88305677`:
https://github.com/Digilent/vivado-boards/tree/d8d43ed9f3f7e367ee3de82782ed601d88305677/new/board_files/zybo/B.4

Board part: `digilentinc.com:zybo:part0:2.0`; device `xc7z010clg400-1`.
Upstream files retain their MIT license notices. SHA256SUMS records downloaded bytes.

The user identified the PCB as ZYBO Rev B and JTAG reports xc7z010.
Digilent's original ZYBO reference manual applies to Rev B:
https://digilent.com/reference/_media/zybo:zybo_rm.pdf

The upstream directory is named B.4. The older B.3 preset's 158 shared
parameters match B.4 exactly; B.4 includes additional explicit parameters.
B.4 configures the original board's DDR3 and UART1 on MIO 48/49, as described
in the Rev B manual. This is the original ZYBO preset, not Zybo Z7.

The demo script loads this local repository; no global Vivado installation changes
are needed. Board-specific implementation and hardware operation remain untested.
