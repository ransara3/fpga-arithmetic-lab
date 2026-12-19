# USER-RUN ONLY: resets the Zynq, programs volatile PL, initializes PS/DDR,
# downloads demo.elf, and resumes CPU0. Does not write flash/SD.
# /home/ransara/2025.2/Vivado/bin/xsdb demo/scripts/load_no_vitis.tcl
set root [file normalize [file join [file dirname [info script]] ../..]]
set image [file join $root demo build no_vitis]
set xsa [file join $root demo build demo.xsa]
if {![file isfile $xsa]} {error "Missing exported hardware platform: $xsa"}
foreach name {demo.bit demo.elf ps7_init.tcl hardware.tcl} {
    if {![file isfile [file join $image $name]]} {error "Missing $name; run bash demo/scripts/build_no_vitis.sh first"}
}
source [file join $image hardware.tcl]
connect -url tcp:127.0.0.1:3121
targets -set -nocase -filter {name =~ "APU"}
rst -system
after 1000
targets -set -nocase -filter {name =~ "*Cortex-A9*#0"}
stop
fpga -file [file join $image demo.bit]
# XSDB blocks PL memory reads until the exported hardware memory map is loaded.
# Use the XSA that supplied this bitstream and firmware register addresses.
loadhw $xsa
source [file join $image ps7_init.tcl]
ps7_init
ps7_post_config
set ident [mrd -value [expr {$demo_axi_base + 12}]]
# mrd -value returns a Tcl integer (decimal in Vivado 2025.2).
# Compare numerically; interpreting an unprefixed decimal string with scan %x
# changes its value and incorrectly rejects the correct identification.
if {![string is entier -strict $ident] || $ident != 0x44534431} {
    error "FPGA register identification mismatch: $ident (expected 44534431)"
}
if {[catch {mrd -value [expr {$demo_axi_base + 0xe0}]} feature] ||
    ![string is entier -strict $feature] || $feature != 0x42544e33} {
    error "Synchronized BTN3 image missing: rebuild/export the bitstream/XSA, then run build_no_vitis.sh"
}
dow [file join $image demo.elf]
con
puts "CPU0 running. Open demo/gui.py, click Connect board, upload inputs, then press BTN3."
disconnect