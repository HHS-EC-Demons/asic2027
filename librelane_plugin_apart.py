"""
LibreLane plugin: place registers without a pull from their clock gate.

A net from a clock gate to its registers pulls all of them together, 59 for a
whole slot, while their other wires want them elsewhere. A clock tree finds
them later wherever they are. During global placement these nets count as
reset nets, which a placer leaves out.
"""
import os

from librelane.config import Variable
from librelane.steps import OpenROAD, Step

PLACE = "log_cmd global_placement {*}$arg_list\n"
HIDE = """
set hidden {}
foreach net [$::block getNets] {
  set from [$net getFirstOutput]
  if { $from != "NULL" && [string match $::env(PLACE_APART) [[$from getInst] getName]]
       && [string match "*_lgcp_*" [[[$from getInst] getMaster] getName]] } {
    $net setSigType RESET
    lappend hidden $net
  }
}
puts "[llength $hidden] nets from clock gates pull nothing"
"""
SHOW = "foreach net $hidden { $net setSigType SIGNAL }\n"


@Step.factory.register()
class PlaceApart(OpenROAD.GlobalPlacement):
    id = "Project.PlaceApart"
    name = "Global Placement Without a Pull From Clock Gates"
    config_vars = OpenROAD.GlobalPlacement.config_vars + [
        Variable("PLACE_APART", str, "Names of clock gates whose registers may be anywhere.", default="*stop_*"),
    ]

    def get_script_path(self):
        text = open(super().get_script_path()).read()
        if text.count(PLACE) != 1:
            raise ValueError("no place to hide nets from a placer")
        path = os.path.join(self.step_dir, "gpl.tcl")
        with open(path, "w") as f:
            f.write(text.replace(PLACE, HIDE + PLACE + SHOW))
        return path
