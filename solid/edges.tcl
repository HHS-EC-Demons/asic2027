# slack at three corners and pins past a limit of edges or loads, needs ODB, SDC, SPEF or nothing, and LIBS_slow, LIBS_typ, LIBS_fast
define_corners slow typ fast
foreach corner {slow typ fast} {
  foreach lib $env(LIBS_$corner) { read_liberty -corner $corner $lib }
}
read_db $env(ODB)
read_sdc $env(SDC)
set_propagated_clock [all_clocks]
foreach {layer cap} {Metal2 0.000148 Metal3 0.000213 Metal4 0.000174} {
  set_layer_rc -layer $layer -resistance 0.000515 -capacitance $cap
}
set_wire_rc -signal -layers {Metal2 Metal3 Metal4}
set_wire_rc -clock -layers {Metal2 Metal3 Metal4}
if {[info exists env(SPEF)]} {
  foreach corner {slow typ fast} { read_spef -corner $corner $env(SPEF) }
  puts "WIRES finished"
} else {
  estimate_parasitics -global_routing
  puts "WIRES guessed from global routes"
}
foreach corner {slow typ fast} {
  foreach limit {max_slew max_capacitance} {
    puts "LIMIT $corner $limit"
    if {[catch {report_check_types -$limit -violators -corner $corner} why]} { puts "no list, $why" }
  }
}
puts "LIMIT end end"
foreach corner {slow typ fast} {
  puts "CORNER $corner [worst_slack -max -corner $corner] [worst_slack -min -corner $corner]"
}
