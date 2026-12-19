# Shared by project creation/update. Requires demo_axi_0 in the open BD.
# Adds physical ports and the VERIFIED original ZYBO constraint set.
set root [file normalize [file join [file dirname [info script]] ../..]]
if {[get_property PART [current_project]] ne "xc7z010clg400-1" ||
    [get_property BOARD_PART [current_project]] ne "digilentinc.com:zybo:part0:2.0"} {
    error "Physical pin constraints require the verified original ZYBO Rev B preset"
}
foreach {name direction} {board_sw I board_btn I board_led O} {
    set pin [get_bd_pins demo_axi_0/$name]
    if {![llength [get_bd_ports -quiet $name]]} {
        create_bd_port -dir $direction -from 3 -to 0 $name
    }
    if {![llength [get_bd_nets -quiet -of_objects $pin]]} {
        connect_bd_net [get_bd_ports $name] $pin
    }
}
set constraints [file join $root demo constraints zybo_rev_b_controls.xdc]
if {![llength [get_files -quiet $constraints]]} {
    add_files -fileset constrs_1 $constraints
}
