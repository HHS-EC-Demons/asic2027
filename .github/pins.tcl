# nets, drivers and edges at some pins of our memories after one step of a flow, needs ODB, SDC, SPEF or nothing, and LIBS_slow, LIBS_typ, LIBS_fast
define_corners slow typ fast
foreach corner {slow typ fast} {
  foreach lib $env(LIBS_$corner) { read_liberty -corner $corner $lib }
}
read_db $env(ODB)
read_sdc $env(SDC)
set_propagated_clock [all_clocks]
foreach { layer cap } { Metal2 0.000148 Metal3 0.000213 Metal4 0.000174 } {
  set_layer_rc -layer $layer -resistance 0.000515 -capacitance $cap
}
set_wire_rc -signal -layers {Metal2 Metal3 Metal4}
set_wire_rc -clock -layers {Metal2 Metal3 Metal4}
if { $env(SPEF) ne "" } {
  foreach corner {slow typ fast} { read_spef -corner $corner $env(SPEF) }
  puts "WIRES finished"
} elseif { ![catch { estimate_parasitics -global_routing } why] } {
  puts "WIRES guides"
} else {
  estimate_parasitics -placement
  puts "WIRES places"
}

set block [ord::get_db_block]
set unit [expr double([$block getDbUnitsPerMicron])]
proc um { n } { format %.0f [expr $n / $::unit] }
foreach name $env(PINS) {
  set at [string last / $name]
  set pin [[$block findInst [string range $name 0 $at-1]] findITerm [string range $name $at+1 end]]
  set net [$pin getNet]
  set box [$net getTermBBox]
  set from [$net getFirstOutput]
  set who "a port"
  if { $from ne "NULL" } {
    set who "[[$from getInst] getName] [[[$from getInst] getMaster] getName] at [um [lindex [[$from getInst] getLocation] 0]] [um [lindex [[$from getInst] getLocation] 1]]"
  }
  puts "NET $name | [$net getName] | [llength [$net getITerms]] pins | [um [$box dx]] x [um [$box dy]] um | $who"
  if { [$pin isOutputSignal] } {
    foreach one [$net getITerms] {
      puts "LOAD $name [[$one getInst] getName] [[[$one getInst] getMaster] getName] at [um [lindex [[$one getInst] getLocation] 0]] [um [lindex [[$one getInst] getLocation] 1]]"
    }
  }
  foreach corner {slow typ fast} {
    puts "EDGE $corner $name"
    if { [catch { report_slews -corner $corner [get_pins $name] } why] } { puts "no edge, $why" }
  }
}
foreach corner {slow typ fast} {
  foreach limit {max_slew max_capacitance} {
    puts "LIMIT $corner $limit"
    if { [catch { report_check_types -$limit -violators -corner $corner } why] } { puts "no list, $why" }
  }
}
puts "LIMIT end end"
foreach corner {slow typ fast} {
  if { [catch { puts "SLACK $corner [worst_slack -max -corner $corner] [worst_slack -min -corner $corner]" } why] } { puts "no slack, $why" }
}
puts "ENDS fast"
if { [catch { report_checks -path_delay min -corner fast -group_path_count 8 -format end } why] } { puts "no ends, $why" }
puts "ENDS end"
