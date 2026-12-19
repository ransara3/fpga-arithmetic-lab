launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1
if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} {error "Implementation failed"}
open_run impl_1
report_timing_summary -file [file join [get_property DIRECTORY [current_project]] routed_timing.txt]
if {[llength [get_timing_paths -quiet -delay_type max -slack_lesser_than 0 -max_paths 1]] ||
    [llength [get_timing_paths -quiet -delay_type min -slack_lesser_than 0 -max_paths 1]]} {
    error "Routed timing violations: inspect routed_timing.txt before exporting hardware"
}
set dest [file normalize [file join [get_property DIRECTORY [current_project]] ../demo.xsa]]
write_hw_platform -fixed -include_bit -force -file $dest
puts "Exported $dest"
