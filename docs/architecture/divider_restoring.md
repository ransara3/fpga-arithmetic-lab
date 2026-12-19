# divider_restoring

## Architecture overview

Source of truth: [RTL source](../../rtl/divider_restoring.v). **Confirmed RTL behavior:** unsigned restoring division, consuming 1 dividend bit per working edge, most significant selected bit first. One compare/conditional-subtract recurrence is reused each clock. Runtime widths are 8, 16, 32, 64, 128; the quotient and remainder ports are each 128 bits.

**Confirmed RTL behavior.** All inputs are unsigned. Registers update on the rising edge. `reset` is synchronous, active high, and has priority over all work. It aborts an in-flight operation and clears outputs and internal storage. Outside reset, `done` defaults to zero each clock and is asserted for one clock at completion. `start` is accepted only when the pre-edge `busy` is zero. A start on the completion edge is ignored; a held-high start is accepted on the following edge. There is no queue, overlap, early termination for small operands, or ready/valid interface.

Cycle 0 in the examples is the acceptance edge. Latency L counts subsequent rising edges through the edge asserting `done`, after nonblocking assignments. Including acceptance gives L+1 occupied edges. The minimum acceptance-to-acceptance interval with continuously asserted `start` is L+1 clocks.

`quotient`, `remainder`, and `divide_by_zero` hold through acceptance and work, and update together at completion.

## Mathematical algorithm

For masked dividend X and nonzero divisor D, initialize R=0 and Q=0. Process selected dividend bits b from MSB to LSB:

```text
T = 2*R + b
q = (T >= D)
R_next = q ? T-D : T
Q_next = 2*Q + q
```

Here R/Q/T/q are mathematical aliases for `remainder_register`, `partial_quotient`, `trial_remainder`, `subtraction_decision`, not added RTL registers. The 129-bit trial remainder compares against the zero-extended 128-bit divisor. The invariant 0 <= R < D gives the exact final relation X = Q*D + R. “Restoring” is implemented by keeping the trial value if subtraction is not permitted; no separate restore clock exists.

The incoming bit is dividend_shift[127]. Initial left alignment places the selected dividend MSB in bit 127, then each edge shifts the dividend left by one.

## Input and output signals

| Signal | Direction / RTL type | Bits | Meaning |
|---|---|---|---|
| `clk` | input wire | 1 | Rising-edge clock. |
| `reset` | input wire | 1 | Synchronous active-high reset; highest priority. |
| `start` | input wire | 1 | Accept a new operation only when idle; ignored while busy. |
| `mode` | input wire | 3 | Runtime unsigned operand width; see selection table. |
| `dividend` | input wire | 128 | Unsigned dividend; low selected-width bits used. |
| `divisor` | input wire | 128 | Unsigned divisor; zero detection uses the masked value. |
| `busy` | output reg | 1 | High from acceptance through the working interval; low on completion. |
| `done` | output reg | 1 | One-clock completion pulse; cleared on the next non-reset edge. |
| `quotient` | output reg | 128 | Unsigned quotient; held until completion/reset. |
| `remainder` | output reg | 128 | Unsigned remainder; held until completion/reset. |
| `divide_by_zero` | output reg | 1 | Result status; held until completion/reset, including throughout a new calculation. |

## Internal registers and combinational values

| RTL declaration | Width / array range | Role |
|---|---|---|
| `mode_latched` | [2:0] | Accepted mode for traceability; no subsequent RTL read. |
| `selected_width` | [7:0] | Decoded operand width (8..128), or 0 for invalid mode; stable during work. |
| `dividend_latched` | [127:0] | Masked original dividend, used for divide-by-zero remainder. |
| `divisor_latched` | [127:0] | Masked divisor held throughout operation. |
| `quotient_mask` | [127:0] | All ones in selected width, zero elsewhere, for divide-by-zero quotient. |
| `dividend_shift` | [127:0] | Masked dividend aligned to bit 127; shifts left by 1 or 2 each working edge. |
| `remainder_register` | [128:0] | 129-bit running restoring remainder; initialized to zero. |
| `partial_quotient` | [127:0] | 128-bit quotient under construction; initialized to zero. |
| `iteration_count` | [7:0] | Completed iteration count in multipliers; completed dividend-bit count in dividers. |

Output registers are listed in the signal table and are also clocked storage. Declaration widths are not physical flip-flop counts: unused bits/registers can be removed, equivalent functions merged, and registers replicated during implementation.

First-step wires are `incoming_dividend_bit` (1), `trial_remainder` (129), `subtraction_decision` (1), `next_remainder` (129), and `next_partial_quotient` (128). 

## Datapath description

At acceptance the two operands are masked; the original dividend and selected-width all-ones quotient mask are saved for divide-by-zero. `dividend_shift = masked_dividend << (128-selected_width)` aligns the input stream. Trial remainder formation concatenates the low 128 remainder bits and the incoming bit. Comparison controls subtraction and quotient appending. The next remainder and quotient feed their working registers. Completed outputs use the **next** recurrence results, not the old working values. Only remainder bits [127:0] are exported.

## Control logic description

Priority is reset, idle acceptance, invalid width, masked divisor zero, then normal arithmetic. Invalid mode completes at edge 1 with quotient=0, remainder=0, divide_by_zero=0, even if the raw divisor is zero. For a valid mode with masked divisor zero, edge 1 returns quotient=`quotient_mask` (2^w-1), remainder=masked dividend and divide_by_zero=1. A raw nonzero divisor whose selected low bits are zero therefore follows this exception path.

Normal edges increment `iteration_count` by 1 and shift `dividend_shift` by 1. The terminal test is `iteration_count == selected_width - 1` using the pre-edge count. The last quotient bit is included when the terminal values are exported. The exception paths do not perform normal working-register updates.

## Control-flow diagram and FSM status

There is **no explicit FSM**, state register, state encoding, or state `case` in this module. `busy` and the numeric counters select branches of one clocked process. Boxes below describe actions within a clock edge; they are not invented FSM states. Branch tests and arithmetic read pre-edge register values; nonblocking writes take effect together. The mode `case` decodes a width/size, not a state.

![Clocked control flow](diagrams/divider_restoring_control.svg)

Editable [DOT](diagrams/divider_restoring_control.dot) · [SVG](diagrams/divider_restoring_control.svg) · [PNG](diagrams/divider_restoring_control.png).

## Hardware datapath block diagram

Solid arrows show data dependencies; dashed arrows show controls or labeled wire aliases. Arithmetic boxes are combinational; named clocked storage is described in the register table. Fixed shifts are RTL bit shifts and do not imply barrel shifters. Reset/clock distribution is omitted for readability. This is an RTL diagram, not a claim about one-to-one LUT/adder mapping.

![Hardware datapath](diagrams/divider_restoring_datapath.svg)

Editable [DOT](diagrams/divider_restoring_datapath.dot) · [SVG](diagrams/divider_restoring_datapath.svg) · [PNG](diagrams/divider_restoring_datapath.png).

## Cycle-by-cycle numerical example

Use mode=000 (8 bits), dividend 173 (`10101101`), divisor 13. Expected quotient 13 and remainder 4, since 173=13*13+4. Each row shows the bit consumed that cycle; remainder and quotient are decimal. For compactness `stream` is `dividend_shift >> 120`, the high 8 bits of the actual 128-bit stream register. R and Q are the actual working registers' values.

| Edge | Consumed bits (MSB first) | Within-cycle recurrence(s) | remainder_register | partial_quotient | iteration_count | stream (high 8 bits) | busy / done | quotient / remainder / flag |
|---|---|---|---|---|---|---|---|---|
| 0 | accept | — | 0 | 0 | 0 | 173 | 1 / 0 | 0 / 0 / 0 |
| 1 | 1 | T=1, q=0, R=1, Q=0 | 1 | 0 | 1 | 90 | 1 / 0 | 0 / 0 / 0 |
| 2 | 0 | T=2, q=0, R=2, Q=0 | 2 | 0 | 2 | 180 | 1 / 0 | 0 / 0 / 0 |
| 3 | 1 | T=5, q=0, R=5, Q=0 | 5 | 0 | 3 | 104 | 1 / 0 | 0 / 0 / 0 |
| 4 | 0 | T=10, q=0, R=10, Q=0 | 10 | 0 | 4 | 208 | 1 / 0 | 0 / 0 / 0 |
| 5 | 1 | T=21, q=1, R=8, Q=1 | 8 | 1 | 5 | 160 | 1 / 0 | 0 / 0 / 0 |
| 6 | 1 | T=17, q=1, R=4, Q=3 | 4 | 3 | 6 | 64 | 1 / 0 | 0 / 0 / 0 |
| 7 | 0 | T=8, q=0, R=8, Q=6 | 8 | 6 | 7 | 128 | 1 / 0 | 0 / 0 / 0 |
| 8 | 1 | T=17, q=1, R=4, Q=13 | 4 | 13 | 8 | 0 | 0 / 1 | 13 / 4 / 0 |

At edge 9, start=0 gives busy=0, done=0 and completed outputs remain 13/4/0. Leading quotient zeros are still processed. Special-case example: valid 8-bit 173/0 accepts at edge 0 and completes at edge 1 with quotient=255, remainder=173, flag=1; invalid mode instead returns 0/0/0 at edge 1.

## Execution cycle derivation

No dividend bit is processed on acceptance. Each normal working edge consumes 1 bit; L=w. Widths 8/16/32/64/128 require 8/16/32/64/128 execution clocks. All supported widths are even, so the count reaches the width exactly. Invalid mode or divide-by-zero has L=1, independent of width. Initiation interval is L+1, since a busy completion edge cannot also accept start.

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

The divisor zero test occurs after masking. The original masked dividend is retained specifically to produce the divide-by-zero remainder. Mode validity takes precedence over zero detection.

## Advantages and disadvantages

Advantages: regular unsigned MSB-first recurrence, one reusable compare/subtract step per edge, deterministic latency, well-defined zero-divisor behavior, and routed internal setup/hold pass at 100 MHz. Disadvantages: w execution clocks, maximum-width storage and arithmetic even at small runtime widths, and a high-fanout divisor-dependent output-enable path in this implementation.

## Measured hardware utilization

**Report facts.** Pinned Vivado 2025.2 run `20261215_164110_319385`, `xc7z010clg400-1`, OOC, one fixed hardware configuration, 10 ns clock constraint.

| Stage | LUTs | FFs | CARRY4 | DSP | BRAM |
|---|---|---|---|---|---|
| Synthesis | 820 | 915 | 60 | 0 | 0 |
| Routed | 817 | 915 | 60 | 0 | 0 |

Sources: [synthesis utilization.rpt](../../reports/runs/20261215_164110_319385/divider_restoring/default/synthesis/utilization.rpt), [implementation utilization.rpt](../../reports/runs/20261215_164110_319385/divider_restoring/default/implementation/utilization.rpt), [Vivado synthesis/implementation log](../../reports/runs/20261215_164110_319385/divider_restoring/default/logs/vivado.log).

The LUT/carry datapath handles a 129-bit trial remainder, unsigned compare, conditional subtraction, quotient-bit append, initialization alignment/masking, and exception/output control. Storage includes working quotient/remainder, separate completed outputs, and the original dividend for divide-by-zero. mode_latched and provably unused bits can disappear. The declared clocked bits total 1047, but the report contains 915 FFs; declarations must not be counted as unoptimized physical storage. The single-step loop reuses its compare/subtract network each clock. No divider DSP macro or BRAM is reported.

## Measured critical timing paths

| Stage | Startpoint clock pin | Endpoint | Logic composition | Data delay (logic + route) |
|---|---|---|---|---|
| synthesis | remainder_register_reg[0]/C | remainder_reg[127]/D | 34  (CARRY4=32 LUT2=1 LUT5=1) | 6.456ns  (logic 5.316ns (82.342%)  route 1.140ns (17.658%)) |
| implementation | divisor_latched_reg[17]/C | remainder_reg[113]/CE | 12  (CARRY4=10 LUT3=2) | 6.965ns  (logic 2.747ns (39.438%)  route 4.218ns (60.562%)) |

| Stage | Setup WNS (ns) | Hold WHS (ns) | Setup failing endpoints | Estimated Fmax (MHz) |
|---|---|---|---|---|
| Synthesis | 3.396 | 0.276 | 0 | 151.423 |
| Routed | 2.397 | 0.127 | 0 | 131.527 |

**Confirmed path.** After routing, the worst path is **a clock-enable path**, from `divisor_latched_reg[17]/C` to `remainder_reg[113]/CE`, not a remainder D-input subtract chain. It traverses `busy_i_55`, ten CARRY4s, and `quotient[127]_i_2`. Two final distribution nets have fanouts 262 and 256 and routing delays 1.618 and 1.567 ns. The synthesis worst path is different: remainder_register_reg[0] to remainder_reg[127]/D with 32 CARRY4s.

**Engineering interpretation.** The routed endpoint and high fanout indicate divisor-dependent completion/exception enable distribution as the limiting path in this placement. The exact Boolean meaning of the generated busy_* cells is not proved by their names alone. A general statement that “the subtraction is the critical path” would fail to describe this routed report. The compare/subtract datapath remains part of the architecture but is not the listed worst routed endpoint.

Sources: [synthesis critical_path.rpt](../../reports/runs/20261215_164110_319385/divider_restoring/default/synthesis/critical_path.rpt), [implementation critical_path.rpt](../../reports/runs/20261215_164110_319385/divider_restoring/default/implementation/critical_path.rpt), [implementation top_10_timing_paths.rpt](../../reports/runs/20261215_164110_319385/divider_restoring/default/implementation/top_10_timing_paths.rpt), [implementation timing_summary.rpt](../../reports/runs/20261215_164110_319385/divider_restoring/default/implementation/timing_summary.rpt).

Fmax is the report pipeline estimate `1000 / (10 - same_clock_setup_slack)` MHz, including setup/clock effects; it is not `1000 / data_path_delay`. It has not been established by rerouting at that frequency. External input/output delays are absent, so interface timing is unconstrained. Internal hold timing passes in the pinned run, but successful routing alone does not imply setup timing closure. The DRC includes ZPS7-1 (PS7 not instantiated); see [implementation drc.rpt](../../reports/runs/20261215_164110_319385/divider_restoring/default/implementation/drc.rpt). No synthesis was rerun for this documentation.
