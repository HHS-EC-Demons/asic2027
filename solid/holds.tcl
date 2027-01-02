# flops with little hold slack in a finished layout at one corner, needs LIBS, LAYOUT, CORNER and MOST in ns
foreach lib $env(LIBS) { read_liberty $lib }
set top tt_um_hhs_asic2027
read_verilog $env(LAYOUT)/nl/$top.nl.v
link_design $top
read_sdc $env(LAYOUT)/sdc/$top.sdc
read_spef $env(LAYOUT)/spef/nom/$top.nom.spef
set worst {}
foreach path [find_timing_paths -path_delay min -group_path_count 20000 -slack_max $env(MOST)] {
  set slack [get_property $path slack]
  set end [get_property $path endpoint]
  set room none
  set setup [lindex [find_timing_paths -path_delay max -to $end] 0]
  if {$setup ne ""} { set room [get_property $setup slack] }
  puts "HOLD $env(CORNER) $slack [get_full_name [get_property $path startpoint]] [get_full_name $end] $room"
  lappend worst [list $slack $end]
}
foreach row [lrange [lsort -real -index 0 $worst] 0 2] {
  report_checks -path_delay min -to [lindex $row 1] -format full_clock_expanded -fields {capacitance slew net}
}
puts "HOLDS end"
