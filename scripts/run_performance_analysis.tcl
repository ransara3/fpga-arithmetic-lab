# Non-project hierarchical OOC flow. Invoked once per verified hardware configuration.
set root [file normalize [file join [file dirname [info script]] ..]]
lassign $argv top out period mode
set allowed {multiplier_shift_add multiplier_radix4 divider_restoring divider_two_step matrix_multiplier}
if {$top ni $allowed || ![string is double -strict $period] || $period <= 0} {error "Invalid architecture or clock period"}
foreach d {synthesis implementation checkpoints logs simulation} {file mkdir $out/$d}
set stage initialization
proc status {state reason} {
    global out stage
    set f [open $out/status.tsv w]
    puts $f "state\tstage\treason"
    puts $f "$state\t$stage\t[string map [list \n { } \t { }] $reason]"
    close $f
}
proc reports {dir implemented} {
    global period out
    report_utilization -file $dir/utilization.rpt
    report_utilization -hierarchical -file $dir/utilization_hierarchical.rpt
    report_timing_summary -report_unconstrained -check_timing_verbose -max_paths 10 -file $dir/timing_summary.rpt
    report_timing -max_paths 10 -path_type full_clock_expanded -file $dir/top_10_timing_paths.rpt
    report_clocks -file $dir/clocks.rpt
    check_timing -verbose -file $dir/check_timing.rpt
    report_methodology -file $dir/methodology.rpt
    report_power -file $dir/power.rpt
    report_drc -file $dir/drc.rpt
    set regs [all_registers -clock sys_clk]
    set paths [get_timing_paths -from $regs -to $regs -delay_type max -max_paths 1]
    set f [open $dir/internal_timing.tsv w]
    puts $f "property\tvalue"
    puts $f "clock_period_ns\t$period"
    puts $f "vivado_version\t[version -short]"
    puts $f "physical_io_buffers\t[llength [get_cells -hier -quiet -filter {REF_NAME =~ IBUF* || REF_NAME =~ OBUF* || REF_NAME =~ IOBUF*}]]"
    if {[llength $paths]} {
        set p [lindex $paths 0]
        report_timing -from $regs -to $regs -delay_type max -max_paths 1 -path_type full_clock_expanded -file $dir/critical_path.rpt
        set pf [open $dir/critical_path_properties.rpt w]
        foreach prop [list_property $p] {puts $pf "$prop\t[get_property $prop $p]"}
        close $pf
        foreach prop {SLACK DATAPATH_DELAY DATAPATH_LOGIC_DELAY DATAPATH_NET_DELAY LOGIC_LEVELS STARTPOINT_CLOCK ENDPOINT_CLOCK REQUIREMENT} {
            puts $f "$prop\t[get_property $prop $p]"
        }
    }
    close $f
    if {$implemented} {
        report_route_status -file $dir/route_status.rpt
        report_clock_utilization -file $dir/clock_utilization.rpt
        report_control_sets -verbose -file $dir/control_sets.rpt
    }
}
if {[catch {
    set_param general.maxThreads 4
    set stage synthesis
    # Every source is standalone Verilog-2001. No dependencies or public parameters.
    read_verilog $root/rtl/$top.v
    set x [open $out/clock.xdc w]
    puts $x "create_clock -name sys_clk -period $period \[get_ports clk\]"
    close $x
    read_xdc $out/clock.xdc
    synth_design -top $top -part xc7z010clg400-1 -mode out_of_context
    if {[llength [get_cells -hier -quiet -filter {REF_NAME =~ IBUF* || REF_NAME =~ OBUF* || REF_NAME =~ IOBUF*}]]} {error "Unexpected physical I/O buffers"}
    set c [get_clocks -of_objects [get_ports clk]]
    if {[llength $c] != 1 || abs([get_property PERIOD $c] - $period) > 0.0001} {error "Clock constraint verification failed"}
    # UG905 context: external global buffer location, same for every core.
    if {![llength [get_sites -quiet BUFGCTRL_X0Y0]]} {error "Clock source site unavailable"}
    set_property HD.CLK_SRC BUFGCTRL_X0Y0 [get_ports clk]
    set_property HD.PARTITION 1 [current_design]
    write_checkpoint -force $out/checkpoints/synthesized.dcp
    set stage synthesis_reports
    reports $out/synthesis 0
    set stage synthesis_complete
    status success "OOC synthesis complete"
    if {$mode eq "implementation"} {
        # UG905 module analysis: leave boundary nets as implicit OOC ports.
        # No artificial parent pin locations: only internal timing is evaluated.
        write_xdc -force $out/ooc_context.xdc
        set stage optimization
        opt_design -directive Default
        set stage placement
        place_design -directive Default
        write_checkpoint -force $out/checkpoints/placed.dcp
        set stage physical_optimization
        phys_opt_design -directive Default
        set stage routing
        route_design -directive Default
        report_route_status -file $out/implementation/route_status.rpt
        # Verify every net requiring routing is routed, including no partial/conflict nets.
        set bad [get_nets -hier -quiet -filter {ROUTE_STATUS == UNROUTED || ROUTE_STATUS == PARTIAL || ROUTE_STATUS == CONFLICTS || ROUTE_STATUS == GAPS || ROUTE_STATUS == ANTENNAS || ROUTE_STATUS == UNPLACED || ROUTE_STATUS == UNPLACED_ALL || ROUTE_STATUS == MULTI_DRIVER}]
        if {[llength $bad]} {error "Routing incomplete: [llength $bad] nets"}
        set routing [report_route_status -return_string]
        if {![regexp {# of nets with routing errors[. ]*:[ ]*0[ ]*:} $routing]} {error "Route-status report does not confirm zero routing errors"}
        set sf [open $out/implementation/routing_verification.tsv w]
        puts $sf "property\tvalue"
        puts $sf "routable_internal_errors\t0"
        puts $sf "implicit_boundary_ports\t[llength [get_nets -hier -quiet -filter {ROUTE_STATUS == HIERPORT}]]"
        close $sf
        write_checkpoint -force $out/checkpoints/routed.dcp
        set stage implementation_reports
        reports $out/implementation 1
        set stage complete
        status success "OOC placement and routing complete; inspect timing and DRC separately"
    }
} message options]} {
    status failed $message
    set f [open $out/logs/error.txt w]
    puts $f $message
    puts $f [dict get $options -errorinfo]
    close $f
    puts stderr "FAILED $top at $stage: $message"
    exit 1
}
exit 0
