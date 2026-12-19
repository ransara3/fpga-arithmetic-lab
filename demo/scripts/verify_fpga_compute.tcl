# USER-RUN physical-board check. Requires the demo bitstream/firmware already loaded.
# Disconnect the GUI first. This briefly halts both ARM cores, runs FPGA operations
# through debugger register accesses, and restores each core's original run state.
# It does NOT program/reset the FPGA or load any firmware.
# /home/ransara/2025.2/Vivado/bin/xsdb demo/scripts/verify_fpga_compute.tcl
set root [file normalize [file join [file dirname [info script]] ../..]]
set xsa [file join $root demo build demo.xsa]
set config [file join $root demo build no_vitis hardware.tcl]
if {![file isfile $xsa] || ![file isfile $config]} {error "Build the demo firmware and load the board first"}
source $config
proc select_cpu {n} {
    targets -set -nocase -filter [format {name =~ "*Cortex-A9*#%d"} $n]
}
proc read_reg {offset} {
    set value [mrd -value [expr {$::demo_axi_base+$offset}]]
    if {![string is entier -strict $value]} {error "Invalid register response: $value"}
    return [expr {$value & 0xffffffff}]
}
proc write_reg {offset value} {
    mwr [expr {$::demo_axi_base+$offset}] $value
}
proc expect {actual expected description} {
    if {$actual != $expected} {error "$description: expected $expected, got $actual"}
}
proc read_wide {offset words} {
    set value 0
    for {set i [expr {$words-1}]} {$i>=0} {incr i -1} {
        set value [expr {($value<<32) | [read_reg [expr {$offset+4*$i}]]}]
    }
    return $value
}
proc wait_complete {mask} {
    for {set i 0} {$i<100} {incr i} {
        set status [read_reg 4]
        if {($status & ($mask|1)) == $mask} {return}
        after 1
    }
    error "FPGA completion timeout: status=$status"
}
proc assert_arms_stopped {} {
    foreach n {0 1} {
        select_cpu $n
        if {![string match -nocase *stopped* [state]]} {error "CPU$n is not halted"}
    }
    select_cpu 0
}
proc scalar {op a b mask} {
    assert_arms_stopped
    if {[read_reg 4]&1} {error "FPGA busy: disconnect GUI and retry when idle"}
    # Set all four words, including high zero words, before starting.
    for {set i 0} {$i<4} {incr i} {
        write_reg [expr {0x10+4*$i}] [expr {($a>>(32*$i))&0xffffffff}]
        write_reg [expr {0x20+4*$i}] [expr {($b>>(32*$i))&0xffffffff}]
    }
    write_reg 8 $op
    write_reg 0 1
    wait_complete $mask
    assert_arms_stopped
}
set stopped_cores {}
connect -url tcp:127.0.0.1:3121
set failed [catch {
    foreach n {0 1} {
        select_cpu $n
        set previous [state]
        if {[string match -nocase *running* $previous]} {
            stop
            lappend stopped_cores $n
        } elseif {![string match -nocase *stopped* $previous]} {
            error "Unexpected CPU$n state: $previous"
        }
    }
    select_cpu 0
    loadhw $xsa
    assert_arms_stopped
    expect [read_reg 12] 0x44534431 "Demo wrapper identification"
    puts "Both ARM cores halted. Starting new computations through FPGA registers."

    foreach {a b expected} {13 11 143 17 9 153} {
        scalar 0 $a $b 6
        set p0 [read_wide 0x40 8];set p1 [read_wide 0x60 8]
        set c0 [read_reg 0xc0];set c1 [read_reg 0xc4]
        expect $p0 $expected "Shift-add result";expect $p1 $expected "Radix-4 result"
        expect $c0 8 "Shift-add cycles";expect $c1 4 "Radix-4 cycles"
        puts "PASS FPGA $a x $b: products=$p0/$p1, cycles=$c0/$c1 (ARM cores halted)"
    }
    scalar 0x10 13 3 0x18
    set q0 [read_wide 0x80 4];set r0 [read_wide 0x90 4]
    set q1 [read_wide 0xa0 4];set r1 [read_wide 0xb0 4]
    set c0 [read_reg 0xc8];set c1 [read_reg 0xcc]
    expect $q0 4 "Restoring quotient";expect $r0 1 "Restoring remainder"
    expect $q1 4 "Two-step quotient";expect $r1 1 "Two-step remainder"
    expect $c0 8 "Restoring cycles";expect $c1 4 "Two-step cycles"
    puts "PASS FPGA 13 / 3: quotients=$q0/$q1, remainders=$r0/$r1, cycles=$c0/$c1 (ARM cores halted)"

    set a {1 2 3 4 5 6 7 8 9};set b {9 8 7 6 5 4 3 2 1}
    assert_arms_stopped
    for {set r 0} {$r<3} {incr r} {
        for {set c 0} {$c<3} {incr c} {
            set offset [expr {4*(7*$r+$c)}]
            set dense [expr {3*$r+$c}]
            write_reg [expr {0x400+$offset}] [lindex $a $dense]
            write_reg [expr {0x500+$offset}] [lindex $b $dense]
        }
    }
    write_reg 8 0x20;write_reg 0 1;wait_complete 0x20
    set expected {30 24 18 84 69 54 138 114 90};set matrix {}
    for {set r 0} {$r<3} {incr r} {
        for {set c 0} {$c<3} {incr c} {
            set value [read_reg [expr {0x600+4*(7*$r+$c)}]]
            expect $value [lindex $expected [expr {3*$r+$c}]] "Matrix element ($r,$c)"
            lappend matrix $value
        }
    }
    set cycles [read_reg 0xd0];expect $cycles 9 "Matrix cycles"
    assert_arms_stopped
    puts "PASS FPGA 3x3: result=$matrix, cycles=$cycles (ARM cores halted)"
    puts "PASS physical FPGA compute check: new results read while both ARM cores stayed halted."
} failure]
# Restore only cores that this check stopped; leave initially halted cores halted.
set cleanup_error {}
foreach n $stopped_cores {
    if {[catch {select_cpu $n;con} message]} {append cleanup_error " CPU$n: $message"}
}
disconnect
if {$cleanup_error ne {}} {error "Could not restore ARM run state:$cleanup_error"}
if {$failed} {error $failure}
puts "Original ARM run states restored. Reconnect the GUI and run the same examples."
