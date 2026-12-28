"""
LibreLane plugin with three repair steps.

RepairDesign repairs slow edges without a buffer on every small net. The cell
library limits each output to 8 loads, so a normal repair adds thousands of
buffers, and wires to them fill Metal3. This step gives repair a copy of the
library with a higher limit. Its limits on edges and load stay.

RepairPlacedTiming and RepairTiming, before and after global routing, give hold
repair a setup margin of its own. A register may have both a long and a short
path, and with one margin for both repairs it gets no delay cell even where
slow silicon has time left.
"""
import os
import re
from decimal import Decimal

from librelane.config import Variable
from librelane.steps import OpenROAD, Step


@Step.factory.register()
class RepairDesign(OpenROAD.RepairDesignPostGPL):
    id = "Project.RepairDesign"
    name = "Repair Design With More Loads per Net"

    config_vars = OpenROAD.RepairDesignPostGPL.config_vars + [
        Variable("REPAIR_MAX_FANOUT", int, "Most loads on one net before it gets buffers.", default=32),
    ]

    def run(self, state_in, **kwargs):
        limit = f"default_max_fanout : {self.config['REPAIR_MAX_FANOUT']};"
        libs = {}
        for corner, paths in self.config["CELL_LIBS"].items():
            libs[corner] = []
            for path in paths:
                text, found = re.subn(r"default_max_fanout\s*:\s*[\d.]+\s*;", limit, open(path).read())
                if not found:
                    raise ValueError(f"no fanout limit in {path}")
                copy = os.path.join(self.step_dir, os.path.basename(path))
                with open(copy, "w") as f:
                    f.write(text)
                libs[corner].append(type(path)(copy))
        self.config = self.config.copy(CELL_LIBS=libs)
        return super().run(state_in, **kwargs)


def own_margin(step, path, theirs):
    """a copy of a LibreLane script where hold repair has its own setup margin"""
    text = open(path).read()
    old = f"hold_args -setup_margin $::env({theirs})"
    if text.count(old) != 1:
        raise ValueError(f"no setup margin for hold repair in {path}")
    path = os.path.join(step.step_dir, "repair_timing.tcl")
    with open(path, "w") as f:
        f.write(text.replace(old, "hold_args -setup_margin $::env(REPAIR_HOLD_SETUP_MARGIN)"))
    return path


MARGIN = Variable("REPAIR_HOLD_SETUP_MARGIN", Decimal, "Setup slack that hold repair leaves.", units="ns", default=Decimal("0.5"))


@Step.factory.register()
class RepairTiming(OpenROAD.ResizerTimingPostGRT):
    id = "Project.RepairTiming"
    name = "Repair Timing With a Setup Margin for Hold Repair"
    config_vars = OpenROAD.ResizerTimingPostGRT.config_vars + [MARGIN]

    def get_script_path(self):
        return own_margin(self, super().get_script_path(), "GRT_RESIZER_SETUP_SLACK_MARGIN")


@Step.factory.register()
class RepairPlacedTiming(OpenROAD.ResizerTimingPostCTS):
    id = "Project.RepairPlacedTiming"
    name = "Repair Timing Before Routing With a Setup Margin for Hold Repair"
    config_vars = OpenROAD.ResizerTimingPostCTS.config_vars + [MARGIN]

    def get_script_path(self):
        return own_margin(self, super().get_script_path(), "PL_RESIZER_SETUP_SLACK_MARGIN")
