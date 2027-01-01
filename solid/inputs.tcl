# which flops read each input of a finished layout, which flops read these, and how long a level has to settle between both
foreach lib $env(LIBS) { read_liberty $lib }
set top tt_um_hhs_asic2027
read_verilog $env(LAYOUT)/nl/$top.nl.v
link_design $top
read_sdc $env(LAYOUT)/sdc/$top.sdc
read_spef $env(LAYOUT)/spef/nom/$top.nom.spef

# pins of flops which read one pin or port, one for each name
proc readers {from} {
  set out [dict create]
  foreach pin [all_fanout -flat -endpoints_only -from $from] { dict set out [get_full_name $pin] $pin }
  return $out
}

# all readers of a flop, whichever of its outputs these use
proc behind {cell} {
  set out [dict create]
  foreach pin [get_pins -of_objects $cell] {
    if {[get_property $pin direction] eq "output"} { set out [dict merge $out [readers $pin]] }
  }
  return $out
}

foreach port [all_inputs -no_clocks] {
  set name [get_full_name $port]
  dict for {first pin} [readers $port] {
    set cell [get_cells -of_objects $pin]
    set next [behind $cell]
    set second [lindex [dict keys $next] 0]
    set slack none
    set far 0
    if {$second ne ""} {
      set pin [dict get $next $second]
      set path [lindex [find_timing_paths -path_delay max -from $cell -to $pin] 0]
      if {$path ne ""} { set slack [get_property $path slack] }
      # a second flop is read by many, so this count has to be higher
      set far [dict size [behind [get_cells -of_objects $pin]]]
    }
    puts "IN $env(CORNER) $name $first [dict size $next] $second $slack"
    puts "FAR $env(CORNER) $name $far"
  }
}
puts "IN $env(CORNER) end"
