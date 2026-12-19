# RTL audit and interface contract

## Existing sources inspected

All five cores use `clk`, synchronous active-high `reset`, idle-only `start`,
`busy`, and a one-clock `done` pulse. Inputs/mode latch at start acceptance;
results hold across idle and the next operation until their next completion.
Starts while busy are ignored. The wrapper uses synchronous active-low
`aresetn` converted to the cores' active-high reset; use PS proc_sys_reset's
synchronized peripheral reset, not a raw asynchronous external reset.

| Module | Data ports | Mode | Acceptance-to-done latency |
|---|---|---|---|
| `multiplier_shift_add` | `operand_a/b[127:0]`, `product[255:0]` | `mode[2:0]` | W |
| `multiplier_radix4` | same | same | W/2 |
| `divider_restoring` | `dividend/divisor[127:0]`, `quotient/remainder[127:0]`, `divide_by_zero` | same | W |
| `divider_two_step` | same | same | W/2 |
| `matrix_multiplier` | `load_en`, `load_matrix_b`, `load_index[5:0]`, `load_data[7:0]`, `read_index[5:0]`, async `read_data[18:0]` | `size_mode[1:0]` | N² |

Scalar modes 0/1/2/3/4 select unsigned W=8/16/32/64/128. Inputs are masked to W
inside the cores. Core modes 5–7 return zero after one cycle; the wrapper rejects
invalid starts instead. Divide by zero completes in one cycle, quotient all
ones in W, remainder the masked dividend, and `divide_by_zero=1`.

Matrix modes 0/1/2 select N=3/5/7; mode 3 is invalid (core completes in one cycle
without changing C). A/B elements are **unsigned 8 bits**, C is **19 bits**
(maximum 455175). The physical address is **row*7+column** for all sizes and all
three matrices. Idle loads need `load_en=1,start=0`; start has priority.
Indices 49–63 cannot load and return zero on reads. The wrapper exposes only
valid 0–48 locations. C is asynchronous read and holds until overwritten by the
next matrix computation or reset. Read matrix output only after completion.

The existing testbenches exercise masking, input latching, busy-start rejection,
invalid modes, exact latencies, pulse clearing and retention. They remain intact.

## Shared controls and AXI register map (current version)

The same five original core instances serve switch and GUI inputs. AXI staging
registers are separate from the armed job and the core's run-time snapshot.
BTN0/BTN1 capture four-bit manual operands, BTN2 toggles manual multiply/divide,
and BTN3 starts the armed job. Manual captures select unsigned 8-bit mode and
replace any pending GUI job. Button events are ignored while active/uploading.
All operands/modes are latched again into core run registers at start.

All offsets below are byte offsets. AXI data is 32-bit, aligned, little-endian.
Word 0 contains bits 31:0; operand word 3 bits 127:96; product word 7 bits 255:224.
AW and W are independently buffered and B/R responses held until READY. Invalid
or unaligned accesses return SLVERR. Active data writes return SLVERR; BEGIN and
CANCEL use safe no-op-on-busy handshakes to avoid a race with physical BTN3.

| Offset | Access | Meaning |
|---|---|---|
| 0x000 | W | Exactly 4=BEGIN upload lock; 2=ARM GUI job; 8=CANCEL; 1=immediate START for diagnostics only; 0=no-op |
| 0x004 | R | bit0 active; bits1..5 done: mul baseline/fast, div baseline/fast, matrix; bits8/9 divider zero; bit10 armed; bit11 uploading; bit12 source GUI |
| 0x008 | RW | AXI staging mode bits2:0; operation bits5:4 (0 multiply,1 divide,2 matrix) |
| 0x00C | R | Main wrapper ID 0x44534431 |
| 0x010..0x01C | W | Staging A/dividend, four words |
| 0x020..0x02C | W | Staging B/divisor, four words |
| 0x040..0x05C | R | Baseline 256-bit product |
| 0x060..0x07C | R | Fast 256-bit product |
| 0x080..0x08C | R | Baseline 128-bit quotient |
| 0x090..0x09C | R | Baseline 128-bit remainder |
| 0x0A0..0x0AC | R | Fast 128-bit quotient |
| 0x0B0..0x0BC | R | Fast 128-bit remainder |
| 0x0C0/0x0C4 | R | Baseline/fast multiply cycles |
| 0x0C8/0x0CC | R | Baseline/fast divide cycles |
| 0x0D0 | R | Matrix compute cycles |
| 0x0E0 | R | Capability ID 0x42544E33 (BTN3 synchronized interface) |
| 0x0E4 | R | Selected job: mode2:0, operation5:4, source-GUI bit8 |
| 0x0E8 | R | Revision: capture/select, begin/arm/cancel, start and done events |
| 0x0F0 | R | Run ID: increments only when a job actually starts |
| 0x100..0x10C | R | Selected/captured operand A, four words |
| 0x110..0x11C | R | Selected/captured operand B, four words |
| 0x120 | R | Live switches3:0, buttons7:4, manual A11:8, manual B15:12, manual-divide bit16, actual LEDs23:20 |
| 0x400+4*i | RW | Matrix A 8-bit input/shadow, physical index i=0..48 |
| 0x500+4*i | RW | Matrix B 8-bit input/shadow, physical index i=0..48 |
| 0x600+4*i | R | Matrix C 19-bit result, physical index i=0..48 |

Matrix addressing remains row*7+column for every size. Reads of A/B use shadows
updated on the same load edge as the original matrix core. Selected matrix input
and output windows must be read only as a coherent snapshot, excluding active or
partial uploads when displaying a complete result.

Firmware validates the whole request before BEGIN. BEGIN disarms old jobs and
locks buttons while staging all operands, matrices and mode. If BTN3 already won
a preceding clock, BEGIN returns OK without the lock; firmware checks UPLOADING
and returns busy without any operand writes. ARM atomically selects the GUI job
and releases the lock. **ARM never starts a core.** A fresh BTN3 press is needed;
a press held through upload is not queued. CANCEL disarms an idle job. Immediate
START is retained only for diagnostic scripts, not the GUI workflow.

Each done pulse independently captures that core's result and compute count.
Compute cycle 0 is core start acceptance; the next edge is cycle 1. Registered
done observation is compensated by the counter convention. Counts exclude
uploading, waiting for BTN3, polling and USB overhead. Results hold, but only done
flags indicate validity; capture/arm/cancel clears those flags. Read revision
before and after collecting state; retry on change. Live switch/page movements
do not change revision or captured operands.

## UART protocol v2

ASCII LF-terminated, 115200 baud, 8N1, no flow control. CR is ignored. One UART
request in flight. GUI data entry accepts decimal or 0x hex; numeric data tokens
on the wire are hexadecimal without 0x. Widths, sizes, counters, status and live
bits are decimal. Result/operand hex text is most significant word first.

```text
PING
PONG 2 25000000

UPLOAD MUL <8|16|32|64|128> <A_hex> <B_hex>
UPLOAD DIV <8|16|32|64|128> <A_hex> <B_hex>
UPLOAD MAT <3|5|7> <N*N A hex bytes, dense row order> <N*N B hex bytes>
OK UPLOAD <revision>

CANCEL
OK CANCEL

STATE
STATE <revision> <run_id> <status> <SW|GUI> <MUL|DIV|MAT> <width_or_N> <live> <A_32hex> <B_32hex> <operation_tail>
```

The operation tail is:

- MUL: `<P0_64hex> <P1_64hex> <cycles0> <cycles1>`.
- DIV: `<Q0_32hex> <R0_32hex> <Q1_32hex> <R1_32hex> <cycles0> <cycles1> <zero0> <zero1>`.
- MAT: `<N*N A values, each 8 hex digits> <N*N B values, each 8 hex digits>
  <cycles> <N*N C values, each 8 hex digits>`, all dense row order. Fixed A/B
  scalar slots in the header are unused for matrix jobs.

STATE snapshots are collected into bounded local buffers and revision-checked
before any serialization. Previous result words may be returned while waiting,
but the GUI never displays them as a new result until all selected done flags
are set, active=0 and armed=0. The maximum 7x7 frame fits the 2048-byte GUI bound.
The 1024-byte receive buffer fits every upload. Syntax, token count, range and
mode checks occur before register writes. Bad/oversized lines are discarded
through LF; following requests remain usable. Partial-line idle timeout is 2 s.

`ERR <reason>` indicates failure. `ERR snapshot_busy` is transient and the GUI
retries on the next poll. A one-second FPGA timeout applies only while active;
armed jobs can wait indefinitely for the human press. New firmware checks the
capability ID on PING; old bitstreams return `ERR new_bitstream_required`.

Legacy `MUL`, `DIV`, `MAT` commands without UPLOAD remain immediate diagnostics
with the original `OK MUL`, `OK DIV`, `OK MAT` result formats. The GUI only uses
UPLOAD, STATE and CANCEL, through one serial-owning worker. It never sends an
immediate arithmetic command or hardware START.
