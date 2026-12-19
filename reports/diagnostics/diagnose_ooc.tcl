set root [file normalize [file join [file dirname [info script]] ../..]]
set_param general.maxThreads 4
open_checkpoint $root/reports/runs/20261215_150234_093812/multiplier_shift_add/default/checkpoints/synthesized.dcp
puts [help place_design]
puts [help route_design]
opt_design
place_design
phys_opt_design
route_design
report_route_status -file route_status.rpt
write_checkpoint -force diagnostic_routed.dcp
report_drc -file drc.rpt
foreach s {ANTENNAS UNROUTED PARTIAL CONFLICTS HIERPORT INTRASITE ROUTED} {
 set ns [get_nets -hier -quiet -filter "ROUTE_STATUS == $s"]
 puts "STATUS $s count=[llength $ns] sample=[lrange $ns 0 3]"
}
exit
