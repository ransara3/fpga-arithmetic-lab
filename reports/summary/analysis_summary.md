# Actual performance analysis

- multiplier_shift_add: synthesis success, placement success, routing success, simulation success; OOC placement and routing complete; inspect timing and DRC separately
- multiplier_radix4: synthesis success, placement success, routing success, simulation success; OOC placement and routing complete; inspect timing and DRC separately
- divider_restoring: synthesis success, placement success, routing success, simulation success; OOC placement and routing complete; inspect timing and DRC separately
- divider_two_step: synthesis success, placement success, routing success, simulation success; OOC placement and routing complete; inspect timing and DRC separately
- matrix_multiplier: synthesis success, placement success, routing success, simulation success; OOC placement and routing complete; inspect timing and DRC separately

All cores have fixed hardware widths and runtime modes. No width sweep hardware duplicates.
External input/output delays are absent: interface paths are unconstrained. Fmax is estimated only from the worst same-clock register setup path, and does not establish board interface timing.
Power is vectorless estimation with default activity and environment; confidence and assumptions are in each power report.
Cycles exclude acceptance edge and end at done edge, sampled after nonblocking updates. Matrix loading and asynchronous readout are excluded. Independent continuous-start instrumentation measures acceptance intervals across three consecutive operations per mode. Throughput estimates use measured initiation interval and exclude interface transfers.
Timing violations and DRC details must be reviewed in the stage reports.

## Synthesis metrics

| Core | LUT | FF | WNS (ns) | Estimated Fmax (MHz) | Estimated power (W) | Confidence |
|---|---:|---:|---:|---:|---:|---|
| multiplier_shift_add | 1247.0 | 919.0 | 2.924 | 141.32278123233465 | 0.116 | Medium |
| multiplier_radix4 | 1048.0 | 915.0 | 2.148 | 127.35608762098828 | 0.110 | Medium |
| divider_restoring | 820.0 | 915.0 | 3.396 | 151.42337976983646 | 0.111 | Medium |
| divider_two_step | 1074.0 | 913.0 | -1.843 | 84.43806467955754 | 0.117 | Medium |
| matrix_multiplier | 2215.0 | 1863.0 | -2.393 | 80.69071249899136 | 0.151 | Medium |

Coverage/DRC: multiplier_shift_add: 261.0 inputs and 258.0 outputs without delays; ZPS7-1:Warning; multiplier_radix4: 261.0 inputs and 258.0 outputs without delays; ZPS7-1:Warning; divider_restoring: 261.0 inputs and 259.0 outputs without delays; ZPS7-1:Warning; divider_two_step: 261.0 inputs and 259.0 outputs without delays; ZPS7-1:Warning; matrix_multiplier: 20.0 inputs and 21.0 outputs without delays; ZPS7-1:Warning

## Implementation metrics

| Core | LUT | FF | WNS (ns) | Estimated Fmax (MHz) | Estimated power (W) | Confidence |
|---|---:|---:|---:|---:|---:|---|
| multiplier_shift_add | 1244.0 | 919.0 | 1.237 | 114.11617026132603 | 0.113 | Medium |
| multiplier_radix4 | 1048.0 | 915.0 | 0.227 | 102.32272587741738 | 0.110 | Medium |
| divider_restoring | 817.0 | 915.0 | 2.397 | 131.5270288044193 | 0.109 | Medium |
| divider_two_step | 1070.0 | 913.0 | -3.849 | 72.20737959419452 | 0.115 | Medium |
| matrix_multiplier | 2310.0 | 1890.0 | -3.452 | 74.3383883437407 | 0.163 | Medium |

Coverage/DRC: multiplier_shift_add: 261.0 inputs and 258.0 outputs without delays; ZPS7-1:Warning; multiplier_radix4: 261.0 inputs and 258.0 outputs without delays; ZPS7-1:Warning; divider_restoring: 261.0 inputs and 259.0 outputs without delays; ZPS7-1:Warning; divider_two_step: 261.0 inputs and 259.0 outputs without delays; ZPS7-1:Warning; matrix_multiplier: 20.0 inputs and 21.0 outputs without delays; ZPS7-1:Warning

## Measured normal-operation cycles

| Core | Runtime width / matrix size | Latency cycles | Initiation interval cycles |
|---|---|---:|---:|
| multiplier_shift_add | 8 bits | 8 | 9 |
| multiplier_shift_add | 16 bits | 16 | 17 |
| multiplier_shift_add | 32 bits | 32 | 33 |
| multiplier_shift_add | 64 bits | 64 | 65 |
| multiplier_shift_add | 128 bits | 128 | 129 |
| multiplier_radix4 | 8 bits | 4 | 5 |
| multiplier_radix4 | 16 bits | 8 | 9 |
| multiplier_radix4 | 32 bits | 16 | 17 |
| multiplier_radix4 | 64 bits | 32 | 33 |
| multiplier_radix4 | 128 bits | 64 | 65 |
| divider_restoring | 8 bits | 8 | 9 |
| divider_restoring | 16 bits | 16 | 17 |
| divider_restoring | 32 bits | 32 | 33 |
| divider_restoring | 64 bits | 64 | 65 |
| divider_restoring | 128 bits | 128 | 129 |
| divider_two_step | 8 bits | 4 | 5 |
| divider_two_step | 16 bits | 8 | 9 |
| divider_two_step | 32 bits | 16 | 17 |
| divider_two_step | 64 bits | 32 | 33 |
| divider_two_step | 128 bits | 64 | 65 |
| matrix_multiplier | 3x3 | 9 | 10 |
| matrix_multiplier | 5x5 | 25 | 26 |
| matrix_multiplier | 7x7 | 49 | 50 |

100 MHz latency and throughput are cycle-derived projections, not evidence of timing closure. Inspect WNS/WHS and failing endpoint counts before using that clock. Area-versus-parameter-width plots are omitted because the RTL exposes no such parameters.
