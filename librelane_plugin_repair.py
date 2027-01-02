"""
LibreLane plugin with four repair steps.

RepairDesign and RepairRoutedDesign, after placement and after global routing,
repair slow edges without a buffer on every small net. The cell library limits
each output to 8 loads, so a normal repair adds thousands of buffers, and wires
to them fill Metal3. These steps give repair a copy of the library with a higher
limit. Its limits on edges and load stay.

RepairPlacedTiming and RepairTiming, before and after global routing, give hold
repair setup margins of its own. A register may have both a long and a short
path, and with one margin for both repairs it gets no delay cell even where
slow silicon has time left. Hold repair runs once for each margin, largest
first, so a delay cell only goes on a long path if no other place is left.
Setup repair runs several times as well, smallest margin first, since one run
ends as soon as it gains little and may leave hundreds of paths behind.
RepairAgain does all of this once more after cells have moved.
"""
import os
import re
from decimal import Decimal
from typing import List

from librelane.config import Variable
from librelane.steps import OpenROAD, Step


FANOUT = Variable("REPAIR_MAX_FANOUT", int, "Most loads on one net before it gets buffers.", default=32)


def more_loads(step):
    """gives a step copies of its cell libraries with a higher limit of loads"""
    limit = f"default_max_fanout : {step.config['REPAIR_MAX_FANOUT']};"
    libs = {}
    for corner, paths in step.config["CELL_LIBS"].items():
        libs[corner] = []
        for path in paths:
            text, found = re.subn(r"default_max_fanout\s*:\s*[\d.]+\s*;", limit, open(path).read())
            if not found:
                raise ValueError(f"no fanout limit in {path}")
            copy = os.path.join(step.step_dir, os.path.basename(path))
            with open(copy, "w") as f:
                f.write(text)
            libs[corner].append(type(path)(copy))
    step.config = step.config.copy(CELL_LIBS=libs)


@Step.factory.register()
class RepairDesign(OpenROAD.RepairDesignPostGPL):
    id = "Project.RepairDesign"
    name = "Repair Design With More Loads per Net"
    config_vars = OpenROAD.RepairDesignPostGPL.config_vars + [FANOUT]

    def run(self, state_in, **kwargs):
        more_loads(self)
        return super().run(state_in, **kwargs)


@Step.factory.register()
class RepairRoutedDesign(OpenROAD.RepairDesignPostGRT):
    id = "Project.RepairRoutedDesign"
    name = "Repair Design After Global Routing With More Loads per Net"
    config_vars = OpenROAD.RepairDesignPostGRT.config_vars + [FANOUT]

    def run(self, state_in, **kwargs):
        more_loads(self)
        return super().run(state_in, **kwargs)


def own_margin(step, path, theirs):
    """a copy of a LibreLane script where each repair runs once for each of our margins"""
    text = open(path).read()
    for kind, ours in ("hold", "REPAIR_HOLD_SETUP_MARGIN"), ("setup", "REPAIR_SETUP_MARGIN"):
        run = f"log_cmd repair_timing {{*}}${kind}_args"
        for old, new in ((f"lappend {kind}_args -setup_margin $::env({theirs})", ""),
                         (run, f"foreach margin $::env({ours}) {{ {run} -setup_margin $margin }}")):
            if old not in text:
                raise ValueError(f"no {old} in {path}")
            text = text.replace(old, new)
    path = os.path.join(step.step_dir, "repair_timing.tcl")
    with open(path, "w") as f:
        f.write(text)
    return path


MARGIN = Variable("REPAIR_HOLD_SETUP_MARGIN", List[Decimal], "Setup slack that each pass of hold repair leaves.", units="ns",
                  default=[Decimal("0.5")])
MARGINS = [MARGIN, Variable("REPAIR_SETUP_MARGIN", List[Decimal], "Setup slack that each pass of setup repair is after.", units="ns",
                            default=[Decimal("1")])]


@Step.factory.register()
class RepairTiming(OpenROAD.ResizerTimingPostGRT):
    id = "Project.RepairTiming"
    name = "Repair Timing With a Setup Margin for Hold Repair"
    config_vars = OpenROAD.ResizerTimingPostGRT.config_vars + MARGINS

    def get_script_path(self):
        return own_margin(self, super().get_script_path(), "GRT_RESIZER_SETUP_SLACK_MARGIN")


@Step.factory.register()
class RepairAgain(RepairTiming):
    id = "Project.RepairAgain"
    name = "Repair Timing Once More, From New Places and Routes"


@Step.factory.register()
class RepairPlacedTiming(OpenROAD.ResizerTimingPostCTS):
    id = "Project.RepairPlacedTiming"
    name = "Repair Timing Before Routing With a Setup Margin for Hold Repair"
    config_vars = OpenROAD.ResizerTimingPostCTS.config_vars + MARGINS

    def get_script_path(self):
        return own_margin(self, super().get_script_path(), "PL_RESIZER_SETUP_SLACK_MARGIN")
