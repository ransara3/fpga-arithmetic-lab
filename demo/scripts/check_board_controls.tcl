# Disposable project to validate module refresh, board ports and wrapper generation.
# Does not touch demo_hw.xpr, implement/program hardware, or generate a bitstream.
set root [file normalize [file join [file dirname [info script]] ../..]]
set_param board.repoPaths [list [file join $root demo boards]]
create_project -force controls_check $root/demo/build/board_bd_check -part xc7z010clg400-1
set_property board_part digilentinc.com:zybo:part0:2.0 [current_project]
add_files [glob $root/rtl/*.v]
add_files [glob $root/demo/rtl/*.v]
update_compile_order -fileset sources_1
create_bd_design system
create_bd_cell -type ip -vlnv xilinx.com:ip:processing_system7:* ps7
apply_bd_automation -rule xilinx.com:bd_rule:processing_system7 -config {make_external "FIXED_IO, DDR" apply_board_preset "1"} [get_bd_cells ps7]
set_property -dict [list CONFIG.PCW_USE_M_AXI_GP0 {1} CONFIG.PCW_EN_CLK0_PORT {1} CONFIG.PCW_FPGA0_PERIPHERAL_FREQMHZ {25.000000}] [get_bd_cells ps7]
create_bd_cell -type module -reference demo_axi demo_axi_0
save_bd_design
update_module_reference [get_ips system_demo_axi_0_0]
apply_bd_automation -rule xilinx.com:bd_rule:axi4 -config {Master "/ps7/M_AXI_GP0" Clk_master "/ps7/FCLK_CLK0 (25 MHz)" Clk_slave "/ps7/FCLK_CLK0 (25 MHz)" Clk_xbar "/ps7/FCLK_CLK0 (25 MHz)"} [get_bd_intf_pins demo_axi_0/s_axi]
assign_bd_address
source [file join $root demo scripts board_ports.tcl]
validate_bd_design
save_bd_design
make_wrapper -files [get_files system.bd] -top -force
foreach name {board_sw board_btn board_led} {
    if {![llength [get_bd_nets -quiet -of_objects [get_bd_ports $name]]]} {error "Unconnected $name"}
}
puts "PASS original ZYBO board controls: module refresh, external connections, verified XDC, BD validation, wrapper generation"
