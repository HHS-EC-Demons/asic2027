# supply of a finished layout at one corner, needs TECH, CELLS, MEMORIES, LIBS, LAYOUT, VOLTS and CUT
read_lef $env(TECH)
read_lef $env(CELLS)
foreach lef $env(MEMORIES) { read_lef $lef }
foreach lib $env(LIBS) { read_liberty $lib }
set top tt_um_hhs_asic2027
read_def $env(LAYOUT)/def/$top.def
read_sdc $env(LAYOUT)/sdc/$top.sdc
read_spef $env(LAYOUT)/spef/nom/$top.nom.spef
set block [ord::get_db_block]
set metal [[ord::get_db_tech] findLayer Metal4]

# parts of a box below and above a memory
proc parts {box y0 y1} {
  lassign $box xa ya xb yb
  set out {}
  if {$ya < $y0} { lappend out [list $xa $ya $xb $y0] }
  if {$yb > $y1} { lappend out [list $xa $y1 $xb $yb] }
  return $out
}

# a fault on purpose, all metal of one supply leaves the space over one memory
proc cut {name supply} {
  global block metal
  set over [[$block findInst $name] getBBox]
  lassign [list [$over xMin] [$over yMin] [$over xMax] [$over yMax]] x0 y0 x1 y1
  # a stripe which ends at an edge of a memory still touches its pins there, so leave 2 um more
  set gap [expr {2 * [$block getDbUnitsPerMicron]}]
  incr y0 -$gap
  incr y1 $gap
  set n 0
  foreach wire [[$block findNet $supply] getSWires] {
    foreach s [$wire getWires] {
      if {[$s isVia] || [[$s getTechLayer] getName] ne "Metal4"} { continue }
      if {[$s xMin] < $x0 || [$s xMax] > $x1 || [$s yMin] >= $y1 || [$s yMax] <= $y0} { continue }
      set box [list [$s xMin] [$s yMin] [$s xMax] [$s yMax]]
      odb::dbSBox_destroy $s
      foreach p [parts $box $y0 $y1] { odb::dbSBox_create $wire $metal {*}$p STRIPE }
      incr n
    }
  }
  foreach term [[$block findNet $supply] getBTerms] {
    foreach pin [$term getBPins] {
      set boxes {}
      set over_it 0
      foreach s [$pin getBoxes] {
        set box [list [$s xMin] [$s yMin] [$s xMax] [$s yMax]]
        if {[$s xMin] < $x0 || [$s xMax] > $x1 || [$s yMin] >= $y1 || [$s yMax] <= $y0} {
          lappend boxes $box
        } else {
          lappend boxes {*}[parts $box $y0 $y1]
          set over_it 1
        }
      }
      if {!$over_it} { continue }
      odb::dbBPin_destroy $pin
      set new [odb::dbBPin_create $term]
      $new setPlacementStatus FIRM
      foreach p $boxes { odb::dbBox_create $new $metal {*}$p }
      incr n
    }
  }
  puts "CUT $n boxes of $supply over $name"
}

if {$env(CUT) ne ""} { cut {*}$env(CUT) }

foreach supply {VPWR VGND} {
  puts "GRID $supply"
  if {[catch {check_power_grid -net $supply} why]} { puts "GRID $supply broken $why" } else { puts "GRID $supply whole" }
}
if {$env(CUT) ne "" || $env(ONLY_GRID) ne ""} { exit }

report_power
# sources all along our stripes, then only at their top ends as a worst case
foreach {supply volts} [list VPWR $env(VOLTS) VGND 0] {
  set_pdnsim_net_voltage -net $supply -voltage $volts
  puts "DROP $supply stripes"
  analyze_power_grid -net $supply
  set f [open solid/out/$supply$env(VOLTS).csv w]
  set n 0
  foreach term [[$block findNet $supply] getBTerms] {
    foreach pin [$term getBPins] {
      foreach s [$pin getBoxes] {
        set u [expr {double([$block getDbUnitsPerMicron])}]
        puts $f "[expr {([$s xMin] + [$s xMax]) / 2 / $u}],[expr {[$s yMax] / $u - 1}],1,$volts"
        incr n
      }
    }
  }
  close $f
  puts "DROP $supply ends of $n stripes"
  if {[catch {analyze_power_grid -net $supply -vsrc solid/out/$supply$env(VOLTS).csv} why]} { puts "DROP $supply ends gave no answer, $why" }
}
