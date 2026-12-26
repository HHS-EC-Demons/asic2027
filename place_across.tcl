# places cells on a stretched copy of this die, then maps positions back
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
source $::env(SCRIPTS_DIR)/openroad/common/resizer.tcl

read_current_odb

exec openroad -exit -no_splash $::env(_WIDE_SCRIPT) >@ stdout 2>@ stderr

foreach inst [$::block getInsts] {
    if { ![$inst isFixed] } {
        set waiting([string map {\\ {}} [$inst getName]]) $inst
    }
}
set in [open $::env(STEP_DIR)/wide.txt r]
while { [gets $in line] >= 0 } {
    lassign $line name x y
    $waiting($name) setLocation [expr round($x / $::env(_WIDE_WEIGHT))] $y
    $waiting($name) setPlacementStatus PLACED
    unset waiting($name)
}
close $in
if { [array size waiting] } {
    puts stderr "\[ERROR\] [array size waiting] cells have no position."
    exit 1
}

source $::env(SCRIPTS_DIR)/openroad/common/set_rc.tcl
estimate_parasitics -placement

write_views

report_design_area_metrics
