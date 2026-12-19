# Invoke only after verifying the exact PCB model/revision and installed preset:
# vivado -mode batch -source demo/scripts/create_vivado.tcl -tclargs <board_part>
set root [file normalize [file join [file dirname [info script]] ../..]]
set local_boards [file join $root demo boards]
if {[file isdirectory $local_boards]} {
    set_param board.repoPaths [linsert [get_param board.repoPaths] 0 $local_boards]
}
if {$argc != 1} {error "Supply the exact verified Digilent board_part; no default pinout is used."}
set bp [lindex $argv 0]
if {![llength [get_board_parts -quiet $bp]]} {error "Board preset not installed: $bp"}
set part [get_property PART_NAME [get_board_parts $bp]]
if {![string match "xc7z*" $part]} {error "This demo requires a verified Zynq-7000 board preset"}
create_project demo_hw $root/demo/build/vivado -part $part
set_property board_part $bp [current_project]
add_files [glob $root/rtl/*.v]
add_files [glob $root/demo/rtl/*.v]
update_compile_order -fileset sources_1
create_bd_design system
create_bd_cell -type ip -vlnv xilinx.com:ip:processing_system7:* ps7
apply_bd_automation -rule xilinx.com:bd_rule:processing_system7 -config {make_external "FIXED_IO, DDR" apply_board_preset "1"} [get_bd_cells ps7]
set_property -dict [list CONFIG.PCW_USE_M_AXI_GP0 {1} CONFIG.PCW_EN_CLK0_PORT {1} CONFIG.PCW_FPGA0_PERIPHERAL_FREQMHZ {25.000000}] [get_bd_cells ps7]
create_bd_cell -type module -reference demo_axi demo_axi_0
apply_bd_automation -rule xilinx.com:bd_rule:axi4 -config {Master "/ps7/M_AXI_GP0" Clk_master "/ps7/FCLK_CLK0 (25 MHz)" Clk_slave "/ps7/FCLK_CLK0 (25 MHz)" Clk_xbar "/ps7/FCLK_CLK0 (25 MHz)"} [get_bd_intf_pins demo_axi_0/s_axi]
assign_bd_address
source [file join $root demo scripts board_ports.tcl]
validate_bd_design
save_bd_design
make_wrapper -files [get_files system.bd] -top
add_files $root/demo/build/vivado/demo_hw.gen/sources_1/bd/system/hdl/system_wrapper.v
set_property top system_wrapper [current_fileset]
update_compile_order -fileset sources_1
# Review UART MIO routing, DDR and clock settings against the exact board manual.
# Then source demo/scripts/build_bitstream.tcl in this project.
