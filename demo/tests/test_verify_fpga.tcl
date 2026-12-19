# Offline verifier checks only: every debugger/hardware operation is mocked.
set current -1;set states [dict create 0 Running 1 Stopped]
set mapped 0;set registers [dict create];set starts 0;set bad_id 0
proc connect {args} {}
proc disconnect {} {}
proc loadhw {path} {if {![file isfile $path]} {error "Missing XSA"};set ::mapped 1}
proc targets {args} {
    set filter [lindex $args end]
    if {![regexp {#([01])} $filter -> n]} {error "Expected CPU selection"}
    set ::current $n
}
proc state {} {return [dict get $::states $::current]}
proc stop {} {dict set ::states $::current Stopped}
proc con {} {dict set ::states $::current Running}
proc after {args} {}
proc require_halted {} {
    foreach n {0 1} {if {[dict get $::states $n] ne "Stopped"} {error "Hardware access while CPU$n running"}}
}
proc mrd {flag address} {
    require_halted
    if {!$::mapped || $flag ne "-value"} {error "Missing map or value mode"}
    set off [expr {$address-$::demo_axi_base}]
    if {$off==12} {return [expr {$::bad_id ? 0 : 0x44534431}]}
    if {[dict exists $::registers $off]} {return [dict get $::registers $off]}
    return 0
}
proc mwr {address value} {
    require_halted
    set off [expr {$address-$::demo_axi_base}]
    dict set ::registers $off $value
    if {$off!=0} {return}
    incr ::starts
    set op [dict get $::registers 8]
    # Mock peripheral fixtures only; these expressions do not verify FPGA RTL.
    if {$op==0} {
        set a [dict get $::registers 16];set b [dict get $::registers 32]
        foreach off {64 96} {dict set ::registers $off [expr {$a*$b}]}
        dict set ::registers 192 8;dict set ::registers 196 4;dict set ::registers 4 6
    } elseif {$op==16} {
        foreach {off value} {128 4 144 1 160 4 176 1 200 8 204 4 4 24} {dict set ::registers $off $value}
    } elseif {$op==32} {
        set expected {30 24 18 84 69 54 138 114 90}
        for {set r 0} {$r<3} {incr r} {
            for {set c 0} {$c<3} {incr c} {
                set off [expr {4*(7*$r+$c)}]
                if {[dict get $::registers [expr {0x400+$off}]]!=3*$r+$c+1} {error "Incorrect matrix A load"}
                if {[dict get $::registers [expr {0x500+$off}]]!=9-3*$r-$c} {error "Incorrect matrix B load"}
                dict set ::registers [expr {0x600+$off}] [lindex $expected [expr {3*$r+$c}]]
            }
        }
        dict set ::registers 208 9;dict set ::registers 4 32
    } else {error "Unexpected operation"}
}
# Hide the physical-check success wording when all peripherals are mocked.
rename puts real_puts
proc puts {args} {lappend ::captured_output $args}
set verifier [file join [file dirname [info script]] ../scripts/verify_fpga_compute.tcl]
source $verifier
if {$starts!=4 || [dict get $states 0] ne "Running" || [dict get $states 1] ne "Stopped"} {error "Operations/run-state restoration failed"}
set bad_id 1;set starts 0
if {![catch {source $verifier} message]} {error "Bad identification was accepted"}
if {![string match "Demo wrapper identification:*" $message]} {error "Unexpected failure: $message"}
if {$starts || [dict get $states 0] ne "Running" || [dict get $states 1] ne "Stopped"} {error "Error-path restoration failed"}
real_puts "PASS offline physical-check script: both CPUs halted for all register access, matrix addressing, bad-ID rejection, and original run states restored (all hardware mocked)"
