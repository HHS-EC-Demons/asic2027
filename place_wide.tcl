# places cells on a die stretched sideways, see librelane_plugin_across.py
source $::env(_TCL_ENV_IN)
read_lef $::env(TECH_LEF)
foreach lef $::env(_WIDE_LEFS) {
    read_lef $lef
}
read_def $::env(STEP_DIR)/wide.def

set pad [expr $::env(GPL_CELL_PADDING) / 2]
set args [list -density [expr $::env(PL_TARGET_DENSITY_PCT) / 100.0]]
lappend args -pad_left $pad -pad_right $pad -init_wirelength_coef $::env(PL_WIRE_LENGTH_COEF)
if { [info exists ::env(PL_MAX_PHI_COEFFICIENT)] } {
    lappend args -max_phi_coef $::env(PL_MAX_PHI_COEFFICIENT)
}
puts "global_placement $args"
global_placement {*}$args

set out [open $::env(STEP_DIR)/wide.txt w]
foreach inst [[ord::get_db_block] getInsts] {
    if { ![$inst isFixed] } {
        set box [$inst getBBox]
        puts $out "[string map {\\ {}} [$inst getName]] [$box xMin] [$box yMin]"
    }
}
close $out
