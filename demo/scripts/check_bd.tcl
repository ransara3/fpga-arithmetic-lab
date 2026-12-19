# Integration-only check using generic PS defaults; never use it for a board build.
set root [file normalize [file join [file dirname [info script]] ../..]]
create_project -force integration_check $root/demo/build/bd_check -part xc7z010clg400-1
add_files [glob $root/rtl/*.v]
add_files [glob $root/demo/rtl/*.v]
update_compile_order -fileset sources_1
create_bd_design check
create_bd_cell -type ip -vlnv xilinx.com:ip:processing_system7:* ps7
set_property -dict [list CONFIG.PCW_USE_M_AXI_GP0 {1} CONFIG.PCW_EN_CLK0_PORT {1} CONFIG.PCW_FPGA0_PERIPHERAL_FREQMHZ {25.000000}] [get_bd_cells ps7]
create_bd_cell -type module -reference demo_axi demo_axi_0
puts "INFERRED_AXI: [get_bd_intf_pins demo_axi_0/*]"
apply_bd_automation -rule xilinx.com:bd_rule:axi4 -config {Master "/ps7/M_AXI_GP0" Clk_master "/ps7/FCLK_CLK0 (25 MHz)" Clk_slave "/ps7/FCLK_CLK0 (25 MHz)" Clk_xbar "/ps7/FCLK_CLK0 (25 MHz)"} [get_bd_intf_pins demo_axi_0/s_axi]
assign_bd_address
# Expose the physical ports for structural validation, without assigning board pins.
foreach {name direction} {board_sw I board_btn I board_led O} {
    create_bd_port -dir $direction -from 3 -to 0 $name
    connect_bd_net [get_bd_ports $name] [get_bd_pins demo_axi_0/$name]
}
validate_bd_design
save_bd_design
