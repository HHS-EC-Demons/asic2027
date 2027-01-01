# longest path to each endpoint under MOST ns of slack, as json, needs LIBS, NET, SDC, SPEF or ODB, MOST and OUT
foreach lib $env(LIBS) { read_liberty $lib }
if {[info exists env(ODB)]} {
  read_db $env(ODB)
} else {
  read_verilog $env(NET)
  link_design tt_um_hhs_asic2027
}
read_sdc $env(SDC)
if {[info exists env(SPEF)]} { read_spef $env(SPEF) }
if {[info exists env(ODB)]} {
  set_propagated_clock [all_clocks]
  foreach {layer cap} {Metal2 0.000148 Metal3 0.000213 Metal4 0.000174} {
    set_layer_rc -layer $layer -resistance 0.000515 -capacitance $cap
  }
  set_wire_rc -layer Metal3
  if {[grt::have_routes]} { estimate_parasitics -global_routing } else { estimate_parasitics -placement }
}
puts "WORST [worst_slack -max] [worst_slack -min]"
report_checks -path_delay max -group_path_count 40000 -slack_max $env(MOST) -format json > $env(OUT)
puts "done"
