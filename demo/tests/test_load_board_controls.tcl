# Offline loader verification. No hardware is connected or programmed.
set current -1;set states [dict create 0 Running 1 Running]
set feature_id 0x42544e33;set mapped 0
set calls {}
proc connect {args} {lappend ::calls connect}
proc disconnect {} {lappend ::calls disconnect}
proc targets {args} {
    set filter [lindex $args end]
    if {[regexp {#([01])} $filter -> n]} {set ::current $n} else {set ::current -1}
}
proc state {} {return [dict get $::states $::current]}
proc stop {} {dict set ::states $::current Stopped;lappend ::calls stop}
proc rst {args} {set ::states [dict create 0 Running 1 Running];lappend ::calls rst}
proc after {args} {}
proc fpga {args} {lappend ::calls fpga}
proc loadhw {path} {set ::mapped 1;lappend ::calls loadhw}
proc ps7_init {} {lappend ::calls ps7_init}
proc ps7_post_config {} {lappend ::calls ps7_post_config}
proc mrd {flag address} {
    if {!$::mapped} {error "No memory map"}
    foreach n {0 1} {if {[dict get $::states $n] ne "Stopped"} {error "ARM core still running"}}
    if {$address == $::demo_axi_base+12} {return 1146307633}
    if {$address == $::demo_axi_base+0xe0} {return $::feature_id}
    error "Unexpected register"
}
# Any attempt to run/download firmware would fail because con/dow are undefined.
rename source real_source
proc source {path} {
    if {[file tail $path] ne "ps7_init.tcl"} {uplevel 1 [list real_source $path]}
}
rename puts real_puts
proc puts {args} {}
set loader [file join [file dirname [info script]] ../scripts/load_board_controls.tcl]
real_source $loader
foreach n {0 1} {if {[dict get $states $n] ne "Stopped"} {error "CPU$n not left halted"}}
if {$calls ne {connect rst stop fpga loadhw ps7_init ps7_post_config stop disconnect}} {error "Unexpected loader sequence: $calls"}
set feature_id 0;set calls {};set mapped 0
if {![catch {real_source $loader} message]} {error "Old image accepted"}
if {![string match "Physical-control image missing:*" $message]} {error "Unexpected error: $message"}
real_puts "PASS board-only loader: checks feature ID, initializes hardware, leaves both ARM cores halted, never runs/downloads firmware (all hardware mocked)"
