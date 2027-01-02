# power or slack of a chip, with its finished wires in SPEF or else guessed from where its cells are, needs LIBS, ODB and SDC, and for power VCD and MHZ
foreach lib $env(LIBS) { read_liberty $lib }
read_db $env(ODB)
read_sdc $env(SDC)
if { [info exists env(MHZ)] && $env(MHZ) != 60 } {
  create_clock -name clk -period [expr 1000.0 / $env(MHZ)] [get_ports clk]
}
set_propagated_clock [all_clocks]
if { $env(SPEF) ne "" } {
  read_spef $env(SPEF)
} else {
  foreach { layer cap } { Metal2 0.000148 Metal3 0.000213 Metal4 0.000174 } {
    set_layer_rc -layer $layer -resistance 0.000515 -capacitance $cap
  }
  set_wire_rc -layer Metal3
  estimate_parasitics -placement
}
if { [info exists env(VCD)] } {
  read_vcd -scope tb/user_project $env(VCD)
  report_activity_annotation
  report_power -digits 4
} else {
  report_worst_slack -max -digits 3
  report_worst_slack -min -digits 3
  if { [catch { source power/tree.tcl } why] } { puts "CLOCK unknown, $why" }
}
