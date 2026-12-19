# multiplier_shift_add

## Architecture overview

Source of truth: [RTL source](../../rtl/multiplier_shift_add.v). **Confirmed RTL behavior:** an unsigned iterative binary shift-and-add multiplier with runtime widths 8, 16, 32, 64, and 128 bits. One reusable arithmetic update processes 1 multiplier bit per working edge. The completed result has 256 output bits. 

**Confirmed RTL behavior.** All inputs are unsigned. Registers update on the rising edge. `reset` is synchronous, active high, and has priority over all work. It aborts an in-flight operation and clears outputs and internal storage. Outside reset, `done` defaults to zero each clock and is asserted for one clock at completion. `start` is accepted only when the pre-edge `busy` is zero. A start on the completion edge is ignored; a held-high start is accepted on the following edge. There is no queue, overlap, early termination for small operands, or ready/valid interface.

Cycle 0 in the examples is the acceptance edge. Latency L counts subsequent rising edges through the edge asserting `done`, after nonblocking assignments. Including acceptance gives L+1 occupied edges. The minimum acceptance-to-acceptance interval with continuously asserted `start` is L+1 clocks.

The completed `product` holds throughout idle, acceptance and calculation, then changes on completion. Invalid modes produce zero one clock after acceptance, not immediately on acceptance.

## Mathematical algorithm

Let A and B be the masked operands, S the running sum, M the shifted multiplicand, and Q the shifted multiplier (mathematical aliases for `accumulator`, `multiplicand_shift`, `multiplier_shift`; these are not extra RTL signals). Initialize S=0, M=A, Q=B. Iteration t computes:

```text
d = Q & 1
P = (d == 1) ? M : 0
S_next = S + P
M_next = M << 1
Q_next = Q >> 1
```

After w iterations, `S = A*B`. Equivalently `A*B = sum_t (digit_t * A * 2^(1*t))`. All partial products and sums are 256 bits. A 128-by-128 unsigned product fits 256 bits. The final edge uses `next_accumulator`, so the last digit contribution is included.

## Input and output signals

| Signal | Direction / RTL type | Bits | Meaning |
|---|---|---|---|
| `clk` | input wire | 1 | Rising-edge clock. |
| `reset` | input wire | 1 | Synchronous active-high reset; highest priority. |
| `start` | input wire | 1 | Accept a new operation only when idle; ignored while busy. |
| `mode` | input wire | 3 | Runtime unsigned operand width; see selection table. |
| `operand_a` | input wire | 128 | Multiplicand; low selected-width bits latched at acceptance. |
| `operand_b` | input wire | 128 | Multiplier; low selected-width bits latched at acceptance. |
| `busy` | output reg | 1 | High from acceptance through the working interval; low on completion. |
| `done` | output reg | 1 | One-clock completion pulse; cleared on the next non-reset edge. |
| `product` | output reg | 256 | Unsigned full product, zero outside the valid result width; holds until reset or completion. |

## Internal registers and combinational values

| RTL declaration | Width / array range | Role |
|---|---|---|
| `selected_width` | [7:0] | Decoded operand width (8..128), or 0 for invalid mode; stable during work. |
| `mode_latched` | [2:0] | Accepted mode for traceability; no subsequent RTL read. |
| `multiplicand_shift` | [255:0] | Masked A zero-extended at acceptance; shifted left after each iteration. |
| `multiplier_shift` | [127:0] | Masked B at acceptance; shifted right after each iteration. |
| `accumulator` | [255:0] | Running sum; zero at acceptance, next_accumulator captured on each working edge. |
| `iteration_count` | [7:0] | Completed iteration count in multipliers; completed dividend-bit count in dividers. |

Output registers are listed in the signal table and are also clocked storage. Declaration widths are not physical flip-flop counts: unused bits/registers can be removed, equivalent functions merged, and registers replicated during implementation.

`current_multiplier_bits` is a 1-bit wire; `selected_partial_product` is 256-bit wire; `next_accumulator` is a 256-bit wire. Neither the wires nor the combinational case expression are additional clocked storage.

## Datapath description

At acceptance, the mask function zeroes unused upper input bits and the multiplicand is extended to 256 bits. `multiplier_shift[0:0]` selects the partial product. The accumulator adder feeds both the working sum register and the completed-product register. Working registers shift by 1 after every arithmetic update. The product register is enabled only at completion or reset. Width decode and iteration comparison determine when the next sum is published.

## Control logic description

The branch priority is reset, idle acceptance, invalid-width completion, then arithmetic iteration. Every normal working edge increments `iteration_count` by 1. Completion compares the old count against `selected_width - 1`. Busy clears and done asserts on the same edge as the final sum is exported. Starts while busy are ignored.

## Control-flow diagram and FSM status

There is **no explicit FSM**, state register, state encoding, or state `case` in this module. `busy` and the numeric counters select branches of one clocked process. Boxes below describe actions within a clock edge; they are not invented FSM states. Branch tests and arithmetic read pre-edge register values; nonblocking writes take effect together. The mode `case` decodes a width/size, not a state.

![Clocked control flow](diagrams/multiplier_shift_add_control.svg)

Editable [DOT](diagrams/multiplier_shift_add_control.dot) · [SVG](diagrams/multiplier_shift_add_control.svg) · [PNG](diagrams/multiplier_shift_add_control.png).

## Hardware datapath block diagram

Solid arrows show data dependencies; dashed arrows show controls or labeled wire aliases. Arithmetic boxes are combinational; named clocked storage is described in the register table. Fixed shifts are RTL bit shifts and do not imply barrel shifters. Reset/clock distribution is omitted for readability. This is an RTL diagram, not a claim about one-to-one LUT/adder mapping.

![Hardware datapath](diagrams/multiplier_shift_add_datapath.svg)

Editable [DOT](diagrams/multiplier_shift_add_datapath.dot) · [SVG](diagrams/multiplier_shift_add_datapath.svg) · [PNG](diagrams/multiplier_shift_add_datapath.png).

## Cycle-by-cycle numerical example

Use `mode=000` (8 bits), A=13, B=11, expected product 143. All values below are decimal except the explicitly marked multiplier digit. Working-register columns show **post-edge** values. `product` is assumed zero after reset and holds zero until the final edge. `selected digit` and added P use pre-edge values.

| Edge | Selected digit (binary) | Added P | multiplicand_shift | multiplier_shift | accumulator | iteration_count | busy / done | product |
|---|---|---|---|---|---|---|---|---|
| 0 | accept | — | 13 | 11 | 0 | 0 | 1 / 0 | 0 |
| 1 | 1 | 13 | 26 | 5 | 13 | 1 | 1 / 0 | 0 |
| 2 | 1 | 26 | 52 | 2 | 39 | 2 | 1 / 0 | 0 |
| 3 | 0 | 0 | 104 | 1 | 39 | 3 | 1 / 0 | 0 |
| 4 | 1 | 104 | 208 | 0 | 143 | 4 | 1 / 0 | 0 |
| 5 | 0 | 0 | 416 | 0 | 143 | 5 | 1 / 0 | 0 |
| 6 | 0 | 0 | 832 | 0 | 143 | 6 | 1 / 0 | 0 |
| 7 | 0 | 0 | 1664 | 0 | 143 | 7 | 1 / 0 | 0 |
| 8 | 0 | 0 | 3328 | 0 | 143 | 8 | 0 / 1 | 143 |

At edge 9, with start low, `done=0`, `busy=0`, product=143. The example includes leading-zero digits because there is no data-dependent early exit.

## Execution cycle derivation

Acceptance initializes count=0 and performs no multiplication update. One edge consumes 1 bit; the supported widths are all divisible by 1. Thus normal L=w and initiation interval L+1. Widths 8/16/32/64/128 require 8/16/32/64/128 execution clocks. Invalid mode has L=1. Matrix/host/UART transfers are outside this core latency definition.

## Runtime operand-width selection

| `mode` | Width w | Input treatment |
|---|---|---|
| `000` | 8 | Keep low 8 bits, zero upper bits |
| `001` | 16 | Keep low 16 bits, zero upper bits |
| `010` | 32 | Keep low 32 bits, zero upper bits |
| `011` | 64 | Keep low 64 bits, zero upper bits |
| `100` | 128 | Keep low 128 bits, zero upper bits |
| `101`, `110`, `111` | 0 | Mask both operands to zero; invalid operation |

The mode is decoded only on acceptance. `mask_operand` selects a constant low-bit slice and zero extension, and `selected_width` controls the stopping count. Changing the mode or input operands while busy has no effect. `mode_latched` is written but never read by the algorithm and can be optimized away. Width selection is runtime control of a single maximum-width circuit, not a Verilog parameter or a separately synthesized narrow core. Hardware LUT/FF counts therefore remain constant across runtime widths; iteration count and switching activity can change.

## Advantages and disadvantages

Advantages: simple binary recurrence, one conditional add per cycle, exact full-width unsigned result, and a measured routed setup pass at 100 MHz. Disadvantages: one cycle per selected bit, broad accumulator/carry logic, fixed maximum-size storage even for 8-bit operations, and no overlap between operations.

## Measured hardware utilization

**Report facts.** Pinned Vivado 2025.2 run `20261215_164110_319385`, `xc7z010clg400-1`, OOC, one fixed hardware configuration, 10 ns clock constraint.

| Stage | LUTs | FFs | CARRY4 | DSP | BRAM |
|---|---|---|---|---|---|
| Synthesis | 1247 | 919 | 194 | 0 | 0 |
| Routed | 1244 | 919 | 194 | 0 | 0 |

Sources: [synthesis utilization.rpt](../../reports/runs/20261215_164110_319385/multiplier_shift_add/default/synthesis/utilization.rpt), [implementation utilization.rpt](../../reports/runs/20261215_164110_319385/multiplier_shift_add/default/implementation/utilization.rpt), [Vivado synthesis/implementation log](../../reports/runs/20261215_164110_319385/multiplier_shift_add/default/logs/vivado.log).

The datapath stores maximum-width operands, a 256-bit running sum and a separate 256-bit output, and implements conditional addition, width masking, shifting-register input selection, and completion control in LUT/carry logic. The count is for one reused iterative datapath, not 128 replicated multipliers. The declared clocked storage totals 917 bits including the unused 3-bit mode register; 919 physical FFs demonstrate optimization/replication rather than direct declaration counting.

**Report-confirmed comparison.** Radix-4 uses 1048 synthesis LUTs versus 1247 for shift-and-add (199 fewer, 15.96%), and 1048 routed LUTs versus 1244 (196 fewer, 15.76%). Both use zero DSPs and BRAMs. Radix-4 uses 97 CARRY4s versus 194. The synthesis logs' “Detailed RTL Component Info” reports **one three-input 258-bit adder** for radix-4, versus one two-input 256-bit adder for shift-and-add. Thus Vivado has recognized arithmetic across the radix-4 partial-product expression; it has not simply allocated every source `+` as an independent full-width adder.

**Engineering interpretation.** For two unsigned digit bits b0,b1, the radix-4 update is algebraically `accumulator + (b0 ? M : 0) + (b1 ? (M<<1) : 0)`. This exposes a combined arithmetic/selection function which the mapper can factor and pack into LUT and carry resources. The logs show a change from many LUT3 cells (1035 in shift-and-add, 141 in radix-4) to more LUT5/LUT6 cells (9/265 versus 261/641); the utilization report explicitly adjusts physical LUT counts for LUT combining. These primitive counts are not themselves occupied LUT-site totals. The observed adder recognition, packing, and reduced carry use support a mapping-based explanation for this particular result. Exact attribution of every saved LUT to arithmetic factoring, control, or register-input muxing is not available from the flat aggregate reports. No guarantee follows that radix-4 always costs less area on another tool/device/constraint set. Halving the number of *time iterations* explains latency, not spatial LUT count, and this RTL is unsigned base-4 digit selection, not Booth recoding.


## Measured critical timing paths

| Stage | Startpoint clock pin | Endpoint | Logic composition | Data delay (logic + route) |
|---|---|---|---|---|
| synthesis | accumulator_reg[129]/C | product_reg[254]/D | 34  (CARRY4=32 LUT3=2) | 6.928ns  (logic 5.235ns (75.563%)  route 1.693ns (24.437%)) |
| implementation | multiplier_shift_reg[0]_rep/C | product_reg[134]/D | 35  (CARRY4=33 LUT3=2) | 8.731ns  (logic 5.499ns (62.980%)  route 3.232ns (37.020%)) |

| Stage | Setup WNS (ns) | Hold WHS (ns) | Setup failing endpoints | Estimated Fmax (MHz) |
|---|---|---|---|---|
| Synthesis | 2.924 | 0.202 | 0 | 141.323 |
| Routed | 1.237 | 0.042 | 0 | 114.116 |

**Confirmed path.** The routed worst setup path launches from the replicated low multiplier bit `multiplier_shift_reg[0]_rep` and reaches `product_reg[134]/D`. It traverses partial-product selection logic `product[3]_i_4`, 33 CARRY4s, and final LUT logic `product[134]_i_1`. A carry net has fanout 128 and 2.019 ns routing delay; the replicated source net has fanout 128 and 1.213 ns routing delay.

**Engineering interpretation.** Selecting whether to add the multiplicand can change the low-bit carry and propagate toward a high product bit. The wide accumulation chain and distribution of the carry result limit timing; constant one-bit shifts are not the demonstrated bottleneck. Synthesis's worst path instead starts at accumulator_reg[129] and ends at product_reg[254], so the worst launch point changes after implementation.

Sources: [synthesis critical_path.rpt](../../reports/runs/20261215_164110_319385/multiplier_shift_add/default/synthesis/critical_path.rpt), [implementation critical_path.rpt](../../reports/runs/20261215_164110_319385/multiplier_shift_add/default/implementation/critical_path.rpt), [implementation top_10_timing_paths.rpt](../../reports/runs/20261215_164110_319385/multiplier_shift_add/default/implementation/top_10_timing_paths.rpt), [implementation timing_summary.rpt](../../reports/runs/20261215_164110_319385/multiplier_shift_add/default/implementation/timing_summary.rpt).

Fmax is the report pipeline estimate `1000 / (10 - same_clock_setup_slack)` MHz, including setup/clock effects; it is not `1000 / data_path_delay`. It has not been established by rerouting at that frequency. External input/output delays are absent, so interface timing is unconstrained. Internal hold timing passes in the pinned run, but successful routing alone does not imply setup timing closure. The DRC includes ZPS7-1 (PS7 not instantiated); see [implementation drc.rpt](../../reports/runs/20261215_164110_319385/multiplier_shift_add/default/implementation/drc.rpt). No synthesis was rerun for this documentation.
