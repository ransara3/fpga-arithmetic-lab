# Offline control-flow check: mock XSDB commands; do NOT connect to hardware.
set calls {}
set memory_map_loaded 0
set feature_id 0x42544e33
proc connect {args} {lappend ::calls [list connect {*}$args]}
proc targets {args} {lappend ::calls [list targets {*}$args]}
proc rst {args} {lappend ::calls [list rst {*}$args]}
proc after {args} {}
proc stop {} {lappend ::calls stop}
proc fpga {args} {lappend ::calls [list fpga {*}$args]}
proc loadhw {path} {
 if {[file tail $path] ne "demo.xsa" || ![file isfile $path]} {error "Expected exported demo.xsa"}
 set ::memory_map_loaded 1
 lappend ::calls [list loadhw $path]
}
proc ps7_init {} {lappend ::calls ps7_init}
proc ps7_post_config {} {lappend ::calls ps7_post_config}
proc mrd {args} {
 if {!$::memory_map_loaded} {error "PL access blocked: hardware memory map not loaded"}
 lappend ::calls [list mrd {*}$args]
 if {[lindex $args end] == $::demo_axi_base+0xe0} {return $::feature_id}
 return $::returned_id
}
proc dow {args} {lappend ::calls [list dow {*}$args]}
proc con {} {lappend ::calls con}
proc disconnect {} {lappend ::calls disconnect}
# Don't execute Vivado's extracted PS initializer in this mock test.
rename source real_source
proc source {path} {
 if {[file tail $path] ne "ps7_init.tcl"} {uplevel 1 [list real_source $path]}
}
set loader [file join [file dirname [info script]] ../scripts/load_no_vitis.tcl]
foreach returned_id {1146307633 0x44534431} {
 set calls {};set memory_map_loaded 0
 real_source $loader
 set order {}
 foreach call $calls {lappend order [lindex $call 0]}
 if {$order ne {connect targets rst targets stop fpga loadhw ps7_init ps7_post_config mrd mrd dow con disconnect}} {error "Incorrect load order: $order"}
}
foreach returned_id {0xdeadbeef invalid 44534431} {
 set calls {};set memory_map_loaded 0
 if {![catch {real_source $loader} message]} {error "Wrong ID was accepted: $returned_id"}
 if {![string match "FPGA register identification mismatch:*" $message]} {error "Unexpected error: $message"}
 foreach call $calls {
  if {[lindex $call 0] in {dow con}} {error "Firmware was loaded despite wrong ID"}
 }
}
set returned_id 1146307633;set feature_id 0x42544e31;set calls {};set memory_map_loaded 0
if {![catch {real_source $loader} message] || ![string match "Synchronized BTN3 image missing:*" $message]} {error "Old image was accepted"}
foreach call $calls {if {[lindex $call 0] in {dow con}} {error "Firmware loaded on old image"}}
puts "PASS offline loader: decimal/hex IDs accepted, wrong/malformed IDs block firmware, memory map loaded before read (all hardware mocked)"
