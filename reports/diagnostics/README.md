# Preserved baseline diagnostics

- `runs/20261215_150013_853746`: synthesis and original functional simulation passed; report generation stopped on unsupported `redirect`. The first summary attempt also encountered missing matplotlib while the local dependency installation was still running. RTL was unchanged.
- `runs/20261215_150148_595168`: synthesis passed; timing object inspection revealed that `LOGIC_DELAY` is not a Vivado 2025.2 timing-path property. Correct properties are `DATAPATH_LOGIC_DELAY` and `DATAPATH_NET_DELAY`.
- `runs/20261215_150234_093812`: synthesis and placement passed; explicit whole-device partition-pin ranges led to 518 antennas/islands, caught by routing validation. This is a failed run despite route_design returning normally.
- `diagnostics/no_partpins`: diagnostic implementation from the synthesized checkpoint using default OOC module analysis; all 1,386 routable internal nets complete, zero routing errors, 519 implicit OOC boundary nets.
- `runs/20261215_150455_229155`: complete launcher baseline passed synthesis, placement, internal routing, reports, original self-checking simulation, independent initiation-interval simulation, extraction and plotting.
- `runs/20261215_150601_805280`: all-core comparison launched after baseline validation.

Paths above are relative to `reports/`. Failed stages' full Tcl traces are under each configuration's `logs/error.txt`. Installed command help is retained in `tool_help/console2.log`. No errors, timing checks or DRC rules were disabled. Implicit OOC boundary routing is excluded and is not equivalent to final integrated interface closure.
