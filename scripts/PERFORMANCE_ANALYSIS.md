# Phase 3 performance analysis

Run from any directory using the launcher's absolute path:

```bash
/path/to/Individual/run_analysis.sh --architecture multiplier_shift_add
/path/to/Individual/run_analysis.sh --architecture all
/path/to/Individual/run_analysis.sh --architecture divider_two_step --synthesis-only
/path/to/Individual/run_analysis.sh --architecture matrix_multiplier --clock-period 10 --configuration default
```

Defaults are all architectures, 10 ns, synthesis plus implementation and simulation.

Options: `--architecture` accepts all or one exact module name below;
`--configuration default` selects the only verified synthesis configuration;
`--clock-period` accepts positive nanoseconds (default 10); `--synthesis-only`
skips physical implementation; `--skip-simulation` skips functional/cycle checks.
`--help` lists options. `VIVADO` can select an executable; otherwise PATH and
existing common 2025.2 installation directories are searched. `PYTHON` can select
an interpreter with matplotlib. The launcher prefers `reports/.venv/bin/python`
when present. Install dependencies locally if needed:

```bash
python3 -m venv reports/.venv
reports/.venv/bin/pip install -r scripts/performance_requirements.txt
```

## Verified source configuration

| Top / source in rtl/ | Public parameters | Hardware width | Runtime configuration |
|---|---|---|---|
| multiplier_shift_add / multiplier_shift_add.v | None | 128-bit operands, 256-bit result | mode 0..4 = 8,16,32,64,128 |
| multiplier_radix4 / multiplier_radix4.v | None | 128-bit operands, 258-bit accumulator | same mode mapping |
| divider_restoring / divider_restoring.v | None | 128-bit operands, 129-bit remainder register | same mode mapping |
| divider_two_step / divider_two_step.v | None | 128-bit operands, two restoring steps | same mode mapping |
| matrix_multiplier / matrix_multiplier.v | None | unsigned 8-bit elements, 19-bit accumulators, seven lanes | size_mode 0..2 = 3,5,7 |

All sources are standalone Verilog-2001, with no other RTL dependencies and no
public compile-time datapath parameters. `COLUMN` is a matrix generate-loop
localparam, not a user-selectable datapath parameter. Each uses `clk`, synchronous
active-high `reset`, idle `start` acceptance and a one-cycle `done` pulse.
The scripts read only the selected source. No original RTL, testbench, Vivado
project, UART or GUI file is changed. Existing demonstration builds use a
different clock and are not used as Phase 3 timing results.

Hardware is synthesized once per core. Runtime widths/sizes do not create new
hardware utilization records. An area-versus-compile-time-width sweep is therefore
not meaningful for these sources and is deliberately omitted.

## Flow and assumptions

Non-project Vivado batch mode targets `xc7z010clg400-1`. The generated `clock.xdc`
defines `sys_clk` before synthesis. `synth_design -mode out_of_context` removes
ordinary package I/O buffer insertion. Both a zero I/O-buffer count and the clock
period are checked. `HD.PARTITION=1` enables hierarchical OOC implementation;
`HD.CLK_SRC=BUFGCTRL_X0Y0` models an external global clock source, verified to
exist in this part. Boundary nets use UG905 module analysis behavior and are reported as implicit
OOC ports. All routable internal nets must complete with zero routing errors.
No interface route export is claimed. All cores use the same synthesis defaults and Default
opt/place/phys_opt/route directives with four threads. No DRC or timing rules
are disabled, and no bitstream is generated.

References: AMD [UG905 OOC commands](https://docs.amd.com/r/en-US/ug905-vivado-hierarchical-design/Out-of-Context-Commands)
and [context constraints](https://docs.amd.com/r/2021.2-English/ug905-vivado-hierarchical-design/Context-Constraints).
These documented properties are checked against the actual 2025.2 tool during execution.

No external input/output delays, interface loads or board clock jitter are
invented. Interface timing remains unconstrained and is included in timing
coverage reports. Register timing uses the same single-clock assumptions across
all cores. Synthesis timing is an estimate before placement/routing; physical
implementation timing includes actual placement and routed interconnect.
Routed does not mean timing-clean; inspect setup, hold, DRC and methodology
reports. A design can route successfully and fail its 100 MHz timing target.

Estimated minimum period is target period minus the worst same-clock
register-to-register setup slack. Fmax = 1000 / minimum period in ns, only when
start/end clocks and one-cycle requirement match. Critical delay is the data path
of that register path; it need not equal minimum period because clock skew,
uncertainty and setup time contribute. Hold slack is never used for Fmax.

Power is a vectorless Vivado estimate with default switching activity and default
environment, not measured board power. Each power report records activity,
voltage, temperature, environment, confidence and warnings. No SAIF is supplied.

## Simulation and cycle measurements

The original self-checking `tb_multiplier`, `tb_divider`, and
`tb_matrix_multiplier` are compiled and run with xvlog/xelab/xsim. The paired
integer testbenches test both cores; only the selected core's cycles are exported.
They drive before acceptance, sample after nonblocking updates, and count from
the acceptance edge to done. The existing PASS records contain measured cycle
counts; expected counts are used by the original testbenches only for checking.
Failures, missing completion markers and missing cycle records fail the run.
Individual cases, invalid modes and division-by-zero are retained in cycles.json
and latency_summary.csv. Matrix timing excludes loading/readout.

Latency at 100 MHz = measured cycles * 10 ns even when a different target period
was selected. This is an arithmetic projection; use only when timing permits.
Latency at estimated Fmax = cycles * estimated minimum period. The separate `scripts/tb_performance.sv` holds start continuously and measures
three actual accepted operations per runtime configuration. It reports the
acceptance-to-acceptance initiation interval and checks agreement with the original
testbench latency. Estimated core throughput uses frequency / measured interval;
it excludes transfers, matrix loading and result readout. Special/error cases
have no throughput measurement and remain N/A. Cycle speedup compares
normal operations at equal clock frequency, excluding divide-by-zero/invalid mode.

## Output and reproduction

Each invocation creates `reports/runs/<Colombo timestamp>/<top>/default/` with
`synthesis/`, `implementation/`, `simulation/`, `checkpoints/`, and `logs/`.
Checkpoints are synthesized.dcp, placed.dcp (before phys_opt), and routed.dcp.
Report paths are stage-specific; logs include console, Vivado log/journal and
complete Tcl error trace on failure. Work files stay inside these directories.
`manifest.json` records command, FPGA, period and RTL/testbench SHA-256 hashes.
`status.tsv` records final stage/reason; checkpoint existence records completed
milestones. Independent cores continue after failure, with nonzero overall exit.

Each run has its own `summary/`, including all CSVs, analysis_summary.md and plots.
`reports/summary/` is a convenience copy of the most recently summarized invocation;
`latest_run.txt` identifies it. Historical run folders are never deleted.
Regenerate summaries using the same Python environment:

```bash
reports/.venv/bin/python scripts/extract_performance_metrics.py reports/runs/TIMESTAMP
```

Unknown values remain N/A. Graphs use only available successful stage data;
missing results are never converted to zero. Synthesis and implementation plots
are separate. Runtime width and matrix size graphs contain measured compute
latency; fixed hardware area must not be presented as runtime area scaling.

## Validation and encountered errors

See `reports/summary/run_status.csv`, each retained run's logs and
`reports/summary/analysis_summary.md` for actual outcomes. The original ordinary
implementation's 520 package I/O limit is addressed by hierarchical OOC analysis,
not an RTL change or a different FPGA. OOC analysis does not establish final
integrated system timing or board power. No hardware programming is performed.

During baseline validation, unsupported `redirect` and the incorrect timing-path
property names LOGIC_DELAY/NET_DELAY were replaced using the installed tool help
and actual timing object properties (DATAPATH_LOGIC_DELAY/DATAPATH_NET_DELAY).
An explicit whole-device HD.PARTPIN_RANGE trial reported 518 antenna/island errors
and failed validation. Its reports are retained. The final flow uses documented
UG905 module analysis: boundary ports are implicit, without fabricated parent
placements. A separate diagnostic run verified all 1,386 internal routable nets
complete and zero routing errors. Thus final routing completion refers to all
routable internal core nets; implicit boundary nets are counted separately in
routing_verification.tsv, and interface-route export/closure is not claimed.
No error or DRC is suppressed to achieve this behavior.

Baseline validated run: `reports/runs/20261215_150455_229155/`. Synthesis,
placement and internal routing succeeded; zero physical I/O buffers, 1,386/1,386
routable nets routed, zero routing errors, 519 implicit boundary nets. Routed
results: 1,244 LUTs, 919 FFs, 194 CARRY4, zero DSP/BRAM; WNS +1.237 ns,
WHS +0.042 ns, critical data delay 8.731 ns, estimated internal Fmax 114.116 MHz.
Power estimate 0.113 W with Medium confidence; DRC ZPS7-1 warns that the standalone
Zynq core lacks a PS7 block. This is retained, not waived, and integration must
provide the PS7 configuration. The all-core run follows this baseline validation.

The local plotting environment is recorded in `reports/python_environment.txt`;
`reports/python_dependencies.log` records its installation.

`validate_performance_results.py` independently checks report completeness, DCP
archive integrity, actual critical-path report values against extracted CSVs,
Fmax arithmetic, internal routing completion, runtime-mode simulation coverage and
original RTL/testbench hashes. The launcher runs it after summary generation;
`summary/validation.json` records its result. Timing failures remain visible even
when artifact validation passes. To validate a retained run manually:

```bash
reports/.venv/bin/python scripts/validate_performance_results.py reports/runs/TIMESTAMP
```

Exit status zero means the requested analysis flow and artifact checks completed;
it does not assert timing closure. Negative WNS/hold slack is retained as an
analysis result in setup_timing_status/hold_timing_status and endpoint counts.
A tool, simulation, extraction, or artifact-validation failure returns nonzero.

## Completed all-core validation

The comparison run is `reports/runs/20261215_150601_805280/`. All five cores
completed synthesis, placement, internal routing, functional simulation and
performance instrumentation. `summary/validation.json` passed with no errors;
original source hashes match. All runs use Vivado 2025.2, xc7z010clg400-1 and 10 ns.

| Core | Routed LUTs | Routed FFs | WNS ns | Estimated internal Fmax MHz |
|---|---:|---:|---:|---:|
| multiplier_shift_add | 1244 | 919 | +1.237 | 114.116 |
| multiplier_radix4 | 1048 | 915 | +0.227 | 102.323 |
| divider_restoring | 817 | 915 | +2.397 | 131.527 |
| divider_two_step | 1070 | 913 | -3.849 | 72.207 |
| matrix_multiplier | 2310 | 1890 | -3.452 | 74.338 |

The last two cores fail the 100 MHz setup constraint, with 258 and 1003 failing
endpoints respectively. All five have zero hold failing endpoints and zero
routing errors. They all use zero DSPs and zero BRAM tiles in these results.
Every default DRC report retains ZPS7-1 (standalone Zynq core lacks a PS7 block).
All reported power confidence levels are Medium. Exact metrics, timing coverage,
individual simulation cases, special cases and 21 PNG graphs are in the summary.

The final summary parser was corrected to read the three-column status.tsv as a
record, separately from the two-column property/value TSVs. Final run_status.csv
contains explicit state, stage and reason fields. No Vivado rerun was required
for that extraction correction. Earlier failed-attempt artifacts remain retained
under their original timestamps; see `reports/diagnostics/README.md`.
