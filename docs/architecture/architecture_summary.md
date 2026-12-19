# Architecture summary and technical evaluation

These documents describe the five standalone files under `rtl/`; they do not describe the UART, board wrapper, GUI, or host protocol. **Confirmed RTL** means a declaration, expression, or clocked assignment directly supports the statement. **Report fact** means an existing Vivado artifact reports the value or mapped cell path. **Engineering interpretation** means an explanation consistent with that evidence, without claiming a unique synthesis cause.

## Architecture documents

- [multiplier_shift_add](multiplier_shift_add.md)
- [multiplier_radix4](multiplier_radix4.md)
- [divider_restoring](divider_restoring.md)
- [divider_two_step](divider_two_step.md)
- [matrix_multiplier](matrix_multiplier.md)

## Provenance and cycle convention

Pinned run: `reports/runs/20261215_164110_319385`, selected by `reports/summary/latest_run.txt` when this documentation was created. Vivado 2025.2, `xc7z010clg400-1`, 10 ns (100 MHz) target, out-of-context synthesis/place/route. All five current RTL SHA-256 values match that run's manifest. See [run manifest](../../reports/runs/20261215_164110_319385/manifest.json) and [verification record](verification/verification.json).

Cycle 0 is acceptance. L counts subsequent rising edges through completion, after nonblocking updates. No explicit FSM exists in any module; each document uses a control-flow diagram of its actual branch structure. All modules have synchronous active-high reset, idle-only start acceptance, one-cycle done, and no overlap between operations. Start held high gives initiation interval L+1. Completed scalar outputs hold through new calculation; matrix C changes by completed row and must be read as a full result after done.

## Algorithms and measured compute cycles

| Architecture | Work per execution edge | L | Supported normal L | Minimum initiation interval |
|---|---|---|---|---|
| multiplier_shift_add | One multiplier bit | w | 8,16,32,64,128 | w+1 |
| multiplier_radix4 | One unsigned base-4 digit (2 bits) | w/2 | 4,8,16,32,64 | w/2+1 |
| divider_restoring | One dividend bit, MSB first | w | 8,16,32,64,128 | w+1 |
| divider_two_step | Two dependent restoring steps | w/2 | 4,8,16,32,64 | w/2+1 |
| matrix_multiplier | One k for all n active columns of one row | n^2 | 9,25,49 | n^2+1 |

The existing [simulation-derived latency table](../../reports/runs/20261215_164110_319385/summary/latency_summary.csv) agrees with these formulas. Invalid modes complete in one clock; dividers also complete divide-by-zero in one clock. Input transfers and matrix loading/readout are excluded.

## Measured hardware and timing

| Core | Synthesis LUT / FF | Routed LUT / FF | CARRY4 | Routed WNS (ns) | Estimated routed Fmax (MHz) | 100 MHz internal setup |
|---|---|---|---|---|---|---|
| multiplier_shift_add | 1247 / 919 | 1244 / 919 | 194 | 1.237 | 114.116 | met |
| multiplier_radix4 | 1048 / 915 | 1048 / 915 | 97 | 0.227 | 102.323 | met |
| divider_restoring | 820 / 915 | 817 / 915 | 60 | 2.397 | 131.527 | met |
| divider_two_step | 1074 / 913 | 1070 / 913 | 110 | -3.849 | 72.207 | violated |
| matrix_multiplier | 2215 / 1863 | 2310 / 1890 | 140 | -3.452 | 74.338 | violated |

All five use zero DSP, BRAM and LUT-as-memory in the pinned utilization reports. All reported internal hold checks pass. [Synthesis summary](../../reports/runs/20261215_164110_319385/summary/synthesis_summary.csv); [implementation summary](../../reports/runs/20261215_164110_319385/summary/implementation_summary.csv).

## Why radix-4 uses fewer LUTs here

**Report-confirmed comparison.** Radix-4 uses 1048 synthesis LUTs versus 1247 for shift-and-add (199 fewer, 15.96%), and 1048 routed LUTs versus 1244 (196 fewer, 15.76%). Both use zero DSPs and BRAMs. Radix-4 uses 97 CARRY4s versus 194. The synthesis logs' “Detailed RTL Component Info” reports **one three-input 258-bit adder** for radix-4, versus one two-input 256-bit adder for shift-and-add. Thus Vivado has recognized arithmetic across the radix-4 partial-product expression; it has not simply allocated every source `+` as an independent full-width adder.

**Engineering interpretation.** For two unsigned digit bits b0,b1, the radix-4 update is algebraically `accumulator + (b0 ? M : 0) + (b1 ? (M<<1) : 0)`. This exposes a combined arithmetic/selection function which the mapper can factor and pack into LUT and carry resources. The logs show a change from many LUT3 cells (1035 in shift-and-add, 141 in radix-4) to more LUT5/LUT6 cells (9/265 versus 261/641); the utilization report explicitly adjusts physical LUT counts for LUT combining. These primitive counts are not themselves occupied LUT-site totals. The observed adder recognition, packing, and reduced carry use support a mapping-based explanation for this particular result. Exact attribution of every saved LUT to arithmetic factoring, control, or register-input muxing is not available from the flat aggregate reports. No guarantee follows that radix-4 always costs less area on another tool/device/constraint set. Halving the number of *time iterations* explains latency, not spatial LUT count, and this RTL is unsigned base-4 digit selection, not Booth recoding.

Sources: [radix-4 synthesis log](../../reports/runs/20261215_164110_319385/multiplier_radix4/default/logs/vivado.log), [shift-and-add synthesis log](../../reports/runs/20261215_164110_319385/multiplier_shift_add/default/logs/vivado.log); each core document links the physical utilization report.

## Why radix-4 has lower execution latency

**RTL confirmed:** it shifts by two, consumes two multiplier bits, and terminates after w/2 iterations instead of w. No assumption about the number of nonzero bits is involved. At a common feasible clock it takes exactly half the compute time. **Report-based projection:** its estimated routed minimum period is 9.773 ns versus 8.763 ns, so execution speedup at each core's own estimated Fmax is 2*8.763/9.773=1.793x. At w=128 these are 625.472 vs 1121.664 ns. These are projections from same-clock setup slack, not newly verified operating points or transfer-inclusive measurements.

## Why two-step division has lower maximum frequency

**RTL confirmed:** the second trial remainder depends on the first next remainder, with no intermediate clocked storage. Both compare/subtract/select recurrences settle in one clock. **Report facts:** 54 routed logic levels including 51 CARRY4s, 13.656 ns data delay, WNS=-3.849 ns, and estimated Fmax=72.207 MHz, versus restoring's 12 routed levels and 131.527 MHz. Restoring's routed worst endpoint is remainder output **CE**, while two-step's is remainder output **D**; the path reports must not be described as identical chains. The synthesis reports also show deeper two-step logic (54 vs 34 levels). At each estimated Fmax the compute speedup is only 2*7.603/13.849=1.098x. Half the clocks does not guarantee half the time.

## Why the matrix multiplier completes in n squared cycles

**RTL confirmed:** the seven generated column lanes compute all n selected columns concurrently. Each row needs n k-steps, and there are n rows. The final k edge stores all n results with the final product already included and clears sums for the next row. There is no separate store cycle. L=n*n; this is spatially parallel matrix multiplication with serial row/k traversal, not a single multiply-accumulate taking n cubed clocks. Each lane's eight-bit shift-and-add function is itself combinational, so no eight-clock per-product cost exists. Seven physical lanes are present; n=3/5/7 activates 3/5/7 useful product and sum updates per edge. This trades area, muxing, fanout and routing for fewer execution cycles. The routed matrix path is dominated by routing (63.63%), and setup fails at 100 MHz.

## Why resources stay constant across runtime widths and sizes

**RTL confirmed:** there are no width/size parameters changing synthesized declarations. Scalar ports and working datapaths retain their maximum widths; masking and stopping counters choose runtime work. Matrix arrays remain 49 deep with seven lanes and 8-bit inputs/19-bit sums. Inactive columns are gated by conditions, not re-elaborated away. **Report scope:** one synthesized configuration per core was measured, not five width-specific netlists or three size-specific netlists. The same hardware resource count applies to every selected mode. Switching activity, latency, and power under actual workloads may change; runtime selection alone does not prove lower physical area or power.

## Timing-path investigation and limits

The per-core notes cite both synthesized and routed `critical_path.rpt`, `top_10_timing_paths.rpt`, utilization, logs, and timing summaries. Routed limiting paths are:

| Core | Routed source | Routed endpoint | Logic delay ns | Route delay ns |
|---|---|---|---|---|
| multiplier_shift_add | multiplier_shift_reg[0]_rep/C | product_reg[134]/D | 5.499 | 3.232 |
| multiplier_radix4 | multiplier_shift_reg[1]/C | accumulator_reg[165]/D | 5.267 | 4.05 |
| divider_restoring | divisor_latched_reg[17]/C | remainder_reg[113]/CE | 2.747 | 4.218 |
| divider_two_step | divisor_latched_reg[1]/C | remainder_reg[122]/D | 9.293 | 4.363 |
| matrix_multiplier | dot_product_index_reg[1]/C | matrix_c_reg[9][18]/D | 4.835 | 8.459 |

Fmax is `1000/(10 - same_clock_setup_slack_ns)` MHz from the existing extraction flow. It includes clock/setup effects; it is not simply the inverse of data-path delay. No new synthesis, placement or routing was run. Two-step division and matrix multiplication have negative routed setup slack at 100 MHz; 100 MHz latency figures in the existing performance analysis are cycle-based projections for those modules. OOC reports omit external I/O delays and do not establish board interface timing. ZPS7-1 is present in DRC reports. Existing vectorless power reports are estimates, not power measurements.

Aggregate flat utilization and generated cell names do not uniquely assign all LUTs to source expressions or prove each synthesis optimization. Arithmetic factoring and register replication explanations are labeled interpretations where needed. This documentation makes no claim that a different device, constraint, placement seed or synthesis tool would preserve the same relative area/timing results.

## Generated assets and verification

Each core has a control-flow and hardware-datapath DOT file under [diagrams/](diagrams/), plus rendered SVG and PNG (10 diagrams, 30 diagram assets). Markdown embeds SVG and links all formats. [generate_architecture.py](generate_architecture.py) rebuilds notes and renders diagrams with Graphviz; pass `--dot` for a nonstandard executable location. The pinned report run and RTL hashes guard against silently documenting mismatched sources.

[verification/verify_architecture.py](verification/verify_architecture.py) checks all documented numerical traces against an independent recurrence and the actual RTL through an isolated simulation bench, verifies all diagrams render, checks asset signatures and Markdown links, and checks current source/report-manifest hashes. It writes [verification/verification.json](verification/verification.json). [verification/rtl_examples.sv](verification/rtl_examples.sv) is a documentation-only trace bench; original RTL, testbenches, UART, GUI and performance-analysis files are untouched. See the verification record for exact checks and the limitations of simulation and diagram review.
