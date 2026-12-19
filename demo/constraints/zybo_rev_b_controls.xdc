# Original Digilent ZYBO Rev B, NOT Zybo Z7.
# Pin/IOSTANDARD source: demo/boards/zybo/B.4/part0_pins.xml,
# vendored from Digilent/vivado-boards; see demo/boards/README.md.
set_property -dict {PACKAGE_PIN G15 IOSTANDARD LVCMOS33} [get_ports {board_sw[0]}]
set_property -dict {PACKAGE_PIN P15 IOSTANDARD LVCMOS33} [get_ports {board_sw[1]}]
set_property -dict {PACKAGE_PIN W13 IOSTANDARD LVCMOS33} [get_ports {board_sw[2]}]
set_property -dict {PACKAGE_PIN T16 IOSTANDARD LVCMOS33} [get_ports {board_sw[3]}]
set_property -dict {PACKAGE_PIN R18 IOSTANDARD LVCMOS33} [get_ports {board_btn[0]}]
set_property -dict {PACKAGE_PIN P16 IOSTANDARD LVCMOS33} [get_ports {board_btn[1]}]
set_property -dict {PACKAGE_PIN V16 IOSTANDARD LVCMOS33} [get_ports {board_btn[2]}]
set_property -dict {PACKAGE_PIN Y16 IOSTANDARD LVCMOS33} [get_ports {board_btn[3]}]
set_property -dict {PACKAGE_PIN M14 IOSTANDARD LVCMOS33} [get_ports {board_led[0]}]
set_property -dict {PACKAGE_PIN M15 IOSTANDARD LVCMOS33} [get_ports {board_led[1]}]
set_property -dict {PACKAGE_PIN G14 IOSTANDARD LVCMOS33} [get_ports {board_led[2]}]
set_property -dict {PACKAGE_PIN D18 IOSTANDARD LVCMOS33} [get_ports {board_led[3]}]
# Human-operated inputs are asynchronous and pass through ASYNC_REG two-flop
# synchronizers. LEDs have no synchronous external receiver/timing requirement.
set_false_path -from [get_ports {board_sw[*] board_btn[*]}]
set_false_path -to [get_ports {board_led[*]}]
