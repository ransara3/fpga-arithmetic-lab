# Board controls — current mapping

The GUI and physical controls now use the **same arithmetic core instances**.
This replaces the earlier separate manual calculator and its button mapping.

| Control | Function |
|---|---|
| SW3..SW0 | Manual value 0..15 |
| BTN0 | Capture A; reflect it in the GUI |
| BTN1 | Capture B; reflect it in the GUI |
| BTN2 | Toggle manual multiply/divide; no computation |
| BTN3 | Run the armed GUI or switch calculation |

GUI calculations now require **Upload to FPGA**, followed by **BTN3**, including
matrix multiplication. Capturing a switch operand or selecting a manual
operation replaces a waiting GUI upload. Both ARM cores may be halted for the
physical-only proof; GUI synchronization needs the serial firmware running.

See [SYNCHRONIZED_DEMO.md](SYNCHRONIZED_DEMO.md) for the required new
bitstream/firmware build, complete LED pages, GUI workflow and examiner steps.

Quick manual example: capture A=13 (`1101`, BTN0), B=11 (`1011`, BTN1), select
multiply with BTN2 if needed, then press BTN3. Select LED page `0000` to see
`1111` and page `0001` to see `1000`: combined answer **0x8F = 143**.

For divide, capture A=13, B=3, select divide with BTN2, then press BTN3. Page
`0000` shows quotient 4 and page `0001` remainder 1. SW3=1 selects scalar status:
LD0 baseline done, LD1 fast done, LD2 full results agree, LD3 divide-by-zero.
Normal matching completion is `0111`; divide-by-zero completion is `1111`.

The original ZYBO constraints are unchanged and still match all 12 pins in
`boards/zybo/B.4/part0_pins.xml`. Inputs and LEDs are active high, as described
in [section 13 of the original Rev B manual](https://digilent.com/reference/_media/zybo:zybo_rm.pdf).
The default debounce is 10 ms at 25 MHz.
