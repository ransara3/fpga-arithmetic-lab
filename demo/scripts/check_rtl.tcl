# Board-independent elaboration/resource sanity check; does not create a bitstream.
set root [file normalize [file join [file dirname [info script]] ../..]]
read_verilog [glob $root/rtl/*.v]
read_verilog [glob $root/demo/rtl/*.v]
synth_design -top demo_axi -part xc7z010clg400-1 -mode out_of_context
create_clock -name pl_clk -period 40.000 [get_ports aclk]
report_utilization -file $root/demo/build/rtl_utilization.txt
report_timing_summary -file $root/demo/build/rtl_timing.txt
