# worst slack of a finished layout at one corner, with each wire model of TAGS in turn, needs LIBS, LAYOUT, CORNER, TAGS, PINS
foreach lib $env(LIBS) { read_liberty $lib }
set top tt_um_hhs_asic2027
read_verilog $env(LAYOUT)/nl/$top.nl.v
link_design $top
read_sdc $env(LAYOUT)/sdc/$top.sdc
foreach tag $env(TAGS) {
  read_spef solid/out/$tag.spef
  puts "SLACK $env(CORNER) $tag [worst_slack -max] [worst_slack -min]"
}

# slack at single pins, with wires as they are
read_spef solid/out/as_is.spef
foreach name $env(PINS) {
  set pin [get_pins [string map {[ \\[ ] \\]} $name]]
  set slack {}
  foreach mode {max min} {
    set path [lindex [find_timing_paths -path_delay $mode -to $pin] 0]
    lappend slack [expr {$path eq "" ? "none" : [get_property $path slack]}]
  }
  puts "PIN $env(CORNER) $name $slack"
}

# delay from clk to each output and from each input to a first flop, without any margin
unset_timing_derate
foreach mode {min max} {
  foreach bus {uo_out uio_out uio_oe} {
    for {set i 0} {$i < 8} {incr i} {
      foreach edge {rise fall} {
        puts "AT $env(CORNER) $bus $i $edge $mode"
        report_checks -path_delay $mode -${edge}_to [get_ports "$bus\\\[$i\\\]"] -format full
      }
    }
  }
  foreach bus {ui_in uio_in} {
    for {set i 0} {$i < 8} {incr i} {
      puts "AT $env(CORNER) $bus $i any $mode"
      report_checks -path_delay $mode -from [get_ports "$bus\\\[$i\\\]"] -format full
    }
  }
}
puts "AT $env(CORNER) end 0 any max"
