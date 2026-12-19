# Run manually in Vivado Tcl while demo_hw.xpr is open.
# Updates only the generated demo project; does NOT build/program the board.
set root [file normalize [file join [file dirname [info script]] ../..]]
if {![llength [get_projects -quiet]]} {
    open_project [file join $root demo build vivado demo_hw.xpr]
}
if {[file normalize [get_property DIRECTORY [current_project]]] ne
    [file normalize [file join $root demo build vivado]]} {
    error "Open demo/build/vivado/demo_hw.xpr before running this update"
}
foreach source_file [glob $root/demo/rtl/*.v] {
    if {![llength [get_files -quiet $source_file]]} {add_files $source_file}
}
update_compile_order -fileset sources_1
open_bd_design [get_files system.bd]
update_module_reference [get_ips system_demo_axi_0_0]
source [file join $root demo scripts board_ports.tcl]
validate_bd_design
save_bd_design
make_wrapper -files [get_files system.bd] -top -force
set wrapper [file join $root demo build vivado demo_hw.gen sources_1 bd system hdl system_wrapper.v]
if {![llength [get_files -quiet $wrapper]]} {add_files $wrapper}
set_property top system_wrapper [current_fileset]
update_compile_order -fileset sources_1
reset_run synth_1
puts "Physical controls added. Now source demo/scripts/build_bitstream.tcl to rebuild/export the XSA."
