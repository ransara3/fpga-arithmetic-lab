# USER-RUN ONLY: reset/program/initialize the board, then leave BOTH ARM cores
# halted. No firmware is downloaded or executed. Buttons/switches drive PL RTL.
set root [file normalize [file join [file dirname [info script]] ../..]]
set image [file join $root demo build no_vitis]
set xsa [file join $root demo build demo.xsa]
foreach path [list $xsa [file join $image demo.bit] [file join $image ps7_init.tcl] [file join $image hardware.tcl]] {
    if {![file isfile $path]} {error "Missing $path; export the new XSA and run build_no_vitis.sh first"}
}
source [file join $image hardware.tcl]
connect -url tcp:127.0.0.1:3121
targets -set -nocase -filter {name =~ "APU"}
rst -system
after 1000
targets -set -nocase -filter {name =~ "*Cortex-A9*#0"}
if {[string match -nocase *running* [state]]} {stop}
fpga -file [file join $image demo.bit]
loadhw $xsa
source [file join $image ps7_init.tcl]
ps7_init
ps7_post_config
foreach n {0 1} {
    targets -set -nocase -filter [format {name =~ "*Cortex-A9*#%d"} $n]
    if {[string match -nocase *running* [state]]} {stop}
    if {![string match -nocase *stopped* [state]]} {error "CPU$n is not halted"}
    puts "CPU$n halted"
}
targets -set -nocase -filter {name =~ "*Cortex-A9*#0"}
set ident [mrd -value [expr {$demo_axi_base+12}]]
if {![string is entier -strict $ident] || $ident!=0x44534431} {error "Demo FPGA identification mismatch: $ident"}
if {[catch {mrd -value [expr {$demo_axi_base+0xe0}]} feature] ||
    ![string is entier -strict $feature] || $feature!=0x42544e33} {
    error "Physical-control image missing: rebuild/export the bitstream/XSA and run build_no_vitis.sh again"
}
puts "Physical calculator ready. BOTH ARM cores remain halted; no application firmware was loaded."
puts {SW[3:0] enter 0..15; BTN0 captures A, BTN1 captures B, BTN2 selects manual multiply/divide, BTN3 runs.}
puts "After calculation: SW3=0, SW1:0=0/1/2/3 selects result pages; SW3=1 shows status."
disconnect
