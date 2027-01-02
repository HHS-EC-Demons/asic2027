# when a clock edge comes to each kind of register, after early.tcl has read a chip
# kinds are registers without a clock gate, behind one, or behind two
proc way { net } {
  set gates ""
  while { [set from [$net getFirstOutput]] != "NULL" } {
    set inst [$from getInst]
    set pin A
    if { [string match "*_lgcp_*" [[$inst getMaster] getName]] } {
      set pin CLK
      append gates [expr { [string match "*stop_*" [$inst getName]] ? "s" : "g" }]
    }
    set net [[$inst findITerm $pin] getNet]
  }
  return [expr { $gates eq "" ? "none" : $gates }]
}
set arrival [expr { [info commands report_arrival] eq "" ? "report_arrivals" : "report_arrival" }]
set said "no registers"
foreach clock [all_registers -clock_pins] {
  set term [sta::sta_to_db_pin $clock]
  set name [[[$term getInst] getMaster] getName]
  if { [string match "*_dfrbp*" $name] } {
    set kind [way [$term getNet]]
  } elseif { [string match "RM_*" $name] } {
    set kind memory
  } else {
    continue
  }
  with_output_to_variable said { $arrival $clock }
  if { [regexp {r (-?\d[\d.]*):(-?\d[\d.]*)} $said - early late] } { lappend times($kind) $late }
}
foreach kind [lsort [array names times]] {
  set all [lsort -real $times($kind)]
  set n [llength $all]
  puts "CLOCK $kind $n registers, first [lindex $all 0] middle [lindex $all [expr $n / 2]] last [lindex $all end] ns"
}
if { ![array size times] } { puts "CLOCK unknown, $said" }
