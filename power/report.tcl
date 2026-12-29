# power of a finished layout from what its gates did, needs LAYOUT, CELLS, MEMORIES, VCD and MHZ
foreach lib [concat $env(CELLS) $env(MEMORIES)] { read_liberty $lib }
set top tt_um_hhs_asic2027
read_verilog $env(LAYOUT)/nl/$top.nl.v
link_design $top
read_sdc $env(LAYOUT)/sdc/$top.sdc
if { $env(MHZ) != 60 } {
  create_clock -name clk -period [expr 1000.0 / $env(MHZ)] [get_ports clk]
  set_propagated_clock [all_clocks]
}
read_spef $env(LAYOUT)/spef/nom/$top.nom.spef
read_vcd -scope tb/user_project $env(VCD)
report_activity_annotation
report_power -digits 4
