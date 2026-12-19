# matrix_multiplier

## Architecture overview

Source of truth: [RTL source](../../rtl/matrix_multiplier.v). **Confirmed RTL behavior:** unsigned 8-bit matrices, runtime n=3,5,7, fixed storage for 7x7 inputs/results, and seven spatial column lanes. Each working edge computes one k contribution for all active columns of one row. It computes matrix multiplication, not element-wise multiplication. Completed elements are unsigned 19-bit sums.

**Confirmed RTL behavior.** All inputs are unsigned. Registers update on the rising edge. `reset` is synchronous, active high, and has priority over all work. It aborts an in-flight operation and clears outputs and internal storage. Outside reset, `done` defaults to zero each clock and is asserted for one clock at completion. `start` is accepted only when the pre-edge `busy` is zero. A start on the completion edge is ignored; a held-high start is accepted on the following edge. There is no queue, overlap, early termination for small operands, or ready/valid interface.

Cycle 0 in the examples is the acceptance edge. Latency L counts subsequent rising edges through the edge asserting `done`, after nonblocking assignments. Including acceptance gives L+1 occupied edges. The minimum acceptance-to-acceptance interval with continuously asserted `start` is L+1 clocks.

Loads are permitted only while idle, `start=0`, `load_en=1`, and `load_index<49`. `load_matrix_b` chooses A or B. Start has priority over a simultaneous load, and all loads are ignored while busy. A/B storage holds across operations. C entries hold until reset or a later active-row store. Reading during computation may expose old and new rows together; read the complete result after done. Size=11 accepts a request then pulses done one clock later with C intact.

## Mathematical algorithm

For 0 <= i,j < n:

```text
C[i,j] = sum(k=0..n-1) A[i,k] * B[k,j]
```

The shared row is `current_row=i`; the shared reduction index is `dot_product_index=k`; generated lane j has constant `COLUMN=j`. At each edge, active lane j adds the full product to its running sum. On k=n-1 the final addition goes directly into C[i,j] and its accumulator is cleared. This avoids an extra row-store clock. `multiply_shift_add` is an eight-iteration combinational function, unrolled into hardware; it is not an eight-clock invocation of `multiplier_shift_add`. Its local recurrence adds shifted A for each set bit of B.

Maximum element product is 255*255=65025 (16 bits). Maximum sum is 7*65025=455175 < 2^19=524288. Zero extension `{3'd0, lane_product[j]}` preserves unsigned 19-bit accumulation; no supported input overflows.

## Input and output signals

| Signal | Direction / RTL type | Bits | Meaning |
|---|---|---|---|
| `clk` | input wire | 1 | Rising-edge clock. |
| `reset` | input wire | 1 | Synchronous active-high reset; highest priority. |
| `start` | input wire | 1 | Accept a new operation only when idle; matrix start also takes priority over load. |
| `size_mode` | input wire | 2 | 00=3, 01=5, 10=7; 11 invalid. Latched at acceptance. |
| `load_en` | input wire | 1 | Write one A/B element on an idle edge with start=0 and load_index<49. |
| `load_matrix_b` | input wire | 1 | 1 writes B; 0 writes A. |
| `load_index` | input wire | 6 | Fixed-stride-7 address; 49..63 ignored. |
| `load_data` | input wire | 8 | Unsigned 8-bit matrix element. |
| `read_index` | input wire | 6 | Asynchronous C element address, fixed stride 7. |
| `read_data` | output wire | 19 | Unsigned 19-bit C element; address >=49 returns zero. Read completed matrix after done. |
| `busy` | output reg | 1 | High from acceptance through the working interval; low on completion. |
| `done` | output reg | 1 | One-clock completion pulse; cleared on the next non-reset edge. |

## Internal registers and combinational values

| RTL declaration | Width / array range | Role |
|---|---|---|
| `matrix_a` | [7:0] [0:48] | 49 unsigned 8-bit input elements with row stride 7; loaded only while idle. |
| `matrix_b` | [7:0] [0:48] | 49 unsigned 8-bit input elements with row stride 7; loaded only while idle. |
| `matrix_c` | [18:0] [0:48] | 49 unsigned 19-bit results; each active row written at its final k; other entries hold. |
| `size_mode_latched` | [1:0] | Accepted size mode, written but never read by the algorithm. |
| `matrix_size` | [2:0] | Accepted dimension 3, 5, 7, or 0 for invalid. |
| `current_row` | [2:0] | Row index being computed; increments at row completion except on final row. |
| `dot_product_index` | [2:0] | Shared reduction index k; increments each working edge, wraps to 0 at row completion. |
| `lane_accumulator` | [18:0] [0:6] | Seven 19-bit sums, one per column; cleared at acceptance and each active row store. |

Output registers are listed in the signal table and are also clocked storage. Declaration widths are not physical flip-flop counts: unused bits/registers can be removed, equivalent functions merged, and registers replicated during implementation.

`reset_index` and `lane_index` are integer loop variables, and `lane` is a generate-time `genvar`; none is an explicit runtime loop-counter datapath register. In `multiply_shift_add`, local `sum[15:0]`, `shifted_a[15:0]`, and integer `bit_index` are combinational function temporaries, not clocked registers. `COLUMN` is a 3-bit lane localparam.

`lane_product[0:6]` is an array of 16-bit wires. `first_lane_product` (16) and `first_lane_accumulator` (19) are aliases of lane 0, not additional hardware lanes, registers, or I/O ports. `read_data` is combinational. `index7` is a combinational address function and `multiply_shift_add` is a combinational arithmetic function.

## Datapath description and internal parallelism

`index7(row,column)` evaluates `(row<<3)-row+column`, i.e. 7*row+column, for every supported size. A selector supplies A[i,k] once to all lanes. Each lane independently selects B[k,j], forms one full 8x8 product, and adds it to a 19-bit accumulator. The generate loop instantiates **seven** lane expressions; `COLUMN<matrix_size` makes unused lane products zero. The clocked lane loop updates only lanes j<n. There are therefore n useful products and n useful sum updates per execution edge (3/5/7), with seven physical lane structures retained.

At each final k edge, all n output columns for the current row are stored simultaneously at `matrix_c[index7(current_row,j)]`. There is no single serial C write port in the RTL. The generated combinational bit loop within each product and the seven column lanes provide two levels of internal parallel hardware evaluation. Across rows and reduction terms, execution is sequential. There is no independent lane FSM or registered multiplier pipeline.

A, B and C have 49 entries each. Address selection and asynchronous C readout are part of the datapath. External loading supplies just one A or B element per load edge; it is separate from the parallel compute operation.

## Control logic description

Reset clears all arrays, lane sums, counters and flags. Idle start latches size, sets busy, clears row/k/sums and performs no multiply-accumulate. While busy with matrix_size=0, completion leaves C untouched. During a valid calculation, if k<n-1 active lanes accumulate and k increments. If k=n-1 active lanes store sum+final product and clear their accumulators; k returns to 0. A nonfinal row increments current_row; the final row instead clears busy and asserts done. The final current_row is retained (n-1). The mode case is a decoder, not an FSM state case.

## Control-flow diagram and FSM status

There is **no explicit FSM**, state register, state encoding, or state `case` in this module. `busy` and the numeric counters select branches of one clocked process. Boxes below describe actions within a clock edge; they are not invented FSM states. Branch tests and arithmetic read pre-edge register values; nonblocking writes take effect together. The mode `case` decodes a width/size, not a state.

![Clocked control flow](diagrams/matrix_multiplier_control.svg)

Editable [DOT](diagrams/matrix_multiplier_control.dot) · [SVG](diagrams/matrix_multiplier_control.svg) · [PNG](diagrams/matrix_multiplier_control.png).

## Hardware datapath block diagram

Solid arrows show data dependencies; dashed arrows show controls or labeled wire aliases. Arithmetic boxes are combinational; named clocked storage is described in the register table. Fixed shifts are RTL bit shifts and do not imply barrel shifters. Reset/clock distribution is omitted for readability. This is an RTL diagram, not a claim about one-to-one LUT/adder mapping.

![Hardware datapath](diagrams/matrix_multiplier_datapath.svg)

Editable [DOT](diagrams/matrix_multiplier_datapath.dot) · [SVG](diagrams/matrix_multiplier_datapath.svg) · [PNG](diagrams/matrix_multiplier_datapath.png).

## Cycle-by-cycle numerical example

Use size_mode=00 (3x3). Load both A and B as:

```text
1 2 3
4 5 6
7 8 9
```

For each input matrix, write index/value pairs `0:1, 1:2, 2:3, 7:4, 8:5, 9:6, 14:7, 15:8, 16:9` with one valid load per edge, start=0 and the correct load_matrix_b. This needs 18 load edges; loading is excluded from the following compute latency. Assume reset C=0 before loading. Acceptance edge 0 sets busy=1, done=0, row=k=0 and all lane sums=0. Rows below show pre-edge row/k, product vectors, post-edge accumulators and stores for active lanes 0..2; lanes 3..6 stay zero.

| Edge | Row before | k before | Products lanes 0..2 | Accumulators after | C stores |
|---|---|---|---|---|---|
| 1 | 0 | 0 | (1,2,3) | (1,2,3) | — |
| 2 | 0 | 1 | (8,10,12) | (9,12,15) | — |
| 3 | 0 | 2 | (21,24,27) | (0,0,0) | C[0,0..2]=(30,36,42) |
| 4 | 1 | 0 | (4,8,12) | (4,8,12) | — |
| 5 | 1 | 1 | (20,25,30) | (24,33,42) | — |
| 6 | 1 | 2 | (42,48,54) | (0,0,0) | C[1,0..2]=(66,81,96) |
| 7 | 2 | 0 | (7,14,21) | (7,14,21) | — |
| 8 | 2 | 1 | (32,40,48) | (39,54,69) | — |
| 9 | 2 | 2 | (63,72,81) | (0,0,0) | C[2,0..2]=(102,126,150) |

After edges 1,2,4,5,7,8 the k index advances to 1,2 respectively; edges 3,6,9 reset it to 0. Edges 3 and 6 advance row to 1 and 2; edge 9 retains row=2, sets busy=0 and done=1. All preceding compute edges have busy=1, done=0. Edge 10 with start=0 clears done and holds C. Final C is:

```text
 30  36  42
 66  81  96
102 126 150
```

Read those values at indices 0,1,2; 7,8,9; 14,15,16. Results outside the active 3x3 remain unchanged; address 49 or above returns zero.

## Execution cycle derivation: why n squared

There are n rows. Each row consumes n reduction terms, one term per edge, while all n columns are computed concurrently. Therefore L = n rows * n k-edges/row = **n^2** clocks: 9,25,49. Equivalently n^3 scalar products / n products per clock = n^2 clocks. This relies on sufficient spatial lanes for every selected column and inclusion of the final product in the row-store edge; the RTL implements both. Acceptance is a separate edge; there is no extra row-commit or done edge. Initiation interval is n^2+1 for repeated calculations on already loaded inputs. Invalid size gives L=1.

The n^2 figure excludes matrix loading, asynchronous readout, and UART/GUI/host work. Fresh inputs require at least 2n^2 valid single-element load edges. Loading plus a separate acceptance edge plus compute therefore occupies at least 3n^2+1 rising edges before readout, under this edge-count convention. This is not an end-to-end interface throughput measurement.

## Runtime matrix-size selection

| size_mode | matrix_size | Active lanes | Execution clocks |
|---|---|---|---|
| `00` | 3 | 0..2 | 9 |
| `01` | 5 | 0..4 | 25 |
| `10` | 7 | 0..6 | 49 |
| `11` | 0 | None; C preserved | 1 |

The mode is decoded only on acceptance. size_mode_latched is written but never used afterward; matrix_size controls both counter bounds and lane gating. Neither element bit width nor physical array depth changes. Row stride remains seven even for 3x3 and 5x5, so a compact n*row+column layout would address the wrong elements. Mode changes while busy are ignored. All seven lanes and arrays exist for every runtime size; LUT/FF counts remain constant, while useful activity and cycle counts vary.

## Advantages and disadvantages

Advantages: all columns of a row progress concurrently; n^2 compute clocks; exact unsigned sums without overflow for supported matrices; runtime sizes reuse storage and hardware; no extra finalization edge. Disadvantages: seven combinational multipliers and selection networks consume appreciable area, input loading is serial, the asynchronous C mux contributes interface logic, and the measured implementation misses the 100 MHz setup target. The hardware has fixed 8-bit unsigned elements and fixed maximum dimension seven. There is no overlapped load/compute or atomic full-matrix output update.

## Measured hardware utilization

**Report facts.** Pinned Vivado 2025.2 run `20261215_164110_319385`, `xc7z010clg400-1`, OOC, one fixed hardware configuration, 10 ns clock constraint.

| Stage | LUTs | FFs | CARRY4 | DSP | BRAM |
|---|---|---|---|---|---|
| Synthesis | 2215 | 1863 | 140 | 0 | 0 |
| Routed | 2310 | 1890 | 140 | 0 | 0 |

Sources: [synthesis utilization.rpt](../../reports/runs/20261215_164110_319385/matrix_multiplier/default/synthesis/utilization.rpt), [implementation utilization.rpt](../../reports/runs/20261215_164110_319385/matrix_multiplier/default/implementation/utilization.rpt), [Vivado synthesis/implementation log](../../reports/runs/20261215_164110_319385/matrix_multiplier/default/logs/vivado.log).

RTL storage declarations contain 784 input bits (2 x 49 x 8), 931 result bits (49 x 19), 133 accumulator bits (7 x 19), and 13 control/output bits including the unused size_mode_latched: 1861 clocked bits total. Synthesis reports 1863 FFs and routing 1890: physical optimization can replicate control/data registers, so these are not exact declaration sums. Seven combinational 8-bit shift-and-add products, seven 19-bit accumulation paths, input selection, row-store decoding and asynchronous C readout account for substantial LUT work. Reports confirm zero DSP, zero BRAM, and zero LUT-as-memory: arrays map into registers and selection logic in this implementation. Multiple simultaneous reads/writes and synchronous whole-array reset are consistent with this register-based mapping; the report, rather than the word “matrix” or the function name, establishes the actual resource type. Runtime 3/5/7 selection retains all seven lanes and all 49-entry arrays. Inactive lane products are forced to zero and inactive sums/C entries are held, not physically removed. Extra routed LUT/FF usage relative to synthesis is consistent with physical optimization; exact per-function overhead is not resolved by the flat utilization report.

## Measured critical timing paths

| Stage | Startpoint clock pin | Endpoint | Logic composition | Data delay (logic + route) |
|---|---|---|---|---|
| synthesis | matrix_b_reg[25][3]/C | matrix_c_reg[32][17]/D | 12  (CARRY4=4 LUT3=1 LUT4=1 LUT5=2 LUT6=4) | 11.970ns  (logic 3.944ns (32.949%)  route 8.026ns (67.051%)) |
| implementation | dot_product_index_reg[1]/C | matrix_c_reg[9][18]/D | 16  (CARRY4=5 LUT2=1 LUT3=1 LUT4=2 LUT5=2 LUT6=4 MUXF7=1) | 13.294ns  (logic 4.835ns (36.370%)  route 8.459ns (63.630%)) |

| Stage | Setup WNS (ns) | Hold WHS (ns) | Setup failing endpoints | Estimated Fmax (MHz) |
|---|---|---|---|---|
| Synthesis | -2.393 | 0.202 | 641 | 80.691 |
| Routed | -3.452 | 0.045 | 1003 | 74.338 |

**Confirmed path.** The routed worst path launches at `dot_product_index_reg[1]/C` and ends at `matrix_c_reg[9][18]/D`. The listed chain includes address/selection LUTs, `matrix_c_reg[0][3]_i_6` (MUXF7), arithmetic carry resources, and final `matrix_c[9][18]_i_2` LUT3. It has five CARRY4s and eleven other logic levels; routing contributes 8.459 of 13.294 ns (63.63%). An early selected-address net has fanout 108 and 1.571 ns route delay, and a later arithmetic net has fanout 41 and 1.434 ns route delay. Synthesis's worst path instead starts at matrix_b_reg[25][3] and ends at matrix_c_reg[32][17].

**Engineering interpretation.** Shared k addressing affects input-array multiplexing, then the combinational product and accumulation feeding row storage. Routing between selection and arithmetic, with shared operand/control fanout, explains why parallel lanes increase spatial work per cycle without guaranteeing a high clock rate. The generated cell names do not prove an exact boundary for every function-local addition. At 100 MHz setup fails for 1003 endpoints; the n-squared cycle count is a functional result, not proof that those cycles meet a 10 ns physical period.

Sources: [synthesis critical_path.rpt](../../reports/runs/20261215_164110_319385/matrix_multiplier/default/synthesis/critical_path.rpt), [implementation critical_path.rpt](../../reports/runs/20261215_164110_319385/matrix_multiplier/default/implementation/critical_path.rpt), [implementation top_10_timing_paths.rpt](../../reports/runs/20261215_164110_319385/matrix_multiplier/default/implementation/top_10_timing_paths.rpt), [implementation timing_summary.rpt](../../reports/runs/20261215_164110_319385/matrix_multiplier/default/implementation/timing_summary.rpt).

Fmax is the report pipeline estimate `1000 / (10 - same_clock_setup_slack)` MHz, including setup/clock effects; it is not `1000 / data_path_delay`. It has not been established by rerouting at that frequency. External input/output delays are absent, so interface timing is unconstrained. Internal hold timing passes in the pinned run, but successful routing alone does not imply setup timing closure. The DRC includes ZPS7-1 (PS7 not instantiated); see [implementation drc.rpt](../../reports/runs/20261215_164110_319385/matrix_multiplier/default/implementation/drc.rpt). No synthesis was rerun for this documentation.
