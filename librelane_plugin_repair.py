"""
LibreLane plugin with repair steps, a clock tree and a second pass of placement.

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
"""
import dataclasses
import os
import re
from decimal import Decimal
from typing import List

from librelane.config import Variable
from librelane.steps import OpenROAD, Step


FANOUT = Variable("REPAIR_MAX_FANOUT", int, "Most loads on one net before it gets buffers.", default=32)


def more_loads(step, most=FANOUT):
    """gives a step copies of its cell libraries with a higher limit of loads"""
    limit = f"default_max_fanout : {step.config[most.name]};"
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


SHARE = Variable("REPAIR_MACRO_SHARE", Decimal, "Share of an edge or load limit at pins of a macro which repair goes for.", default=Decimal("1"))


def below_limits(step):
    """gives a step copies of macro libraries with lower limits of edges and loads, since finished wires get longer than a guess"""
    share, macros = float(step.config["REPAIR_MACRO_SHARE"]), {}
    if share == 1:
        return
    for name, macro in step.config["MACROS"].items():
        libs = {}
        for corner, paths in macro.lib.items():
            libs[corner] = []
            for path in paths:
                text, found = re.subn(r'(max_(?:transition|capacitance)\s*:\s*"?)([\d.]+)', lambda m: f"{m[1]}{float(m[2]) * share:.4f}", open(path).read())
                if not found:
                    raise ValueError(f"no limits in {path}")
                copy = os.path.join(step.step_dir, os.path.basename(path))
                with open(copy, "w") as f:
                    f.write(text)
                libs[corner].append(type(path)(copy))
        macros[name] = dataclasses.replace(macro, lib=libs)
    step.config = step.config.copy(MACROS=macros)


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


CLOCK_FANOUT = Variable("CLOCK_MAX_FANOUT", int, "Most registers on one clock buffer.", default=16)


@Step.factory.register()
class ClockTree(OpenROAD.CTS):
    id = "Project.ClockTree"
    name = "Clock Tree With More Registers per Buffer"
    config_vars = OpenROAD.CTS.config_vars + [CLOCK_FANOUT]

    def run(self, state_in, **kwargs):
        more_loads(self, CLOCK_FANOUT)
        return super().run(state_in, **kwargs)


def own_margin(step, path, theirs):
    """a copy of a LibreLane script where hold repair has its own setup margins"""
    text = open(path).read()
    edits = [(f"lappend hold_args -setup_margin $::env({theirs})", ""),
             ("log_cmd repair_timing {*}$hold_args",
              "foreach margin $::env(REPAIR_HOLD_SETUP_MARGIN) { log_cmd repair_timing {*}$hold_args -setup_margin $margin }")]
    if step.config["REPAIR_SETUP_MARGIN"]:
        edits += [(f"lappend setup_args -setup_margin $::env({theirs})", ""),
                  ("log_cmd repair_timing {*}$setup_args",
                   "foreach margin $::env(REPAIR_SETUP_MARGIN) { log_cmd repair_timing {*}$setup_args -setup_margin $margin }")]
    for old, new in edits:
        if old not in text:
            raise ValueError(f"no {old} in {path}")
        text = text.replace(old, new)
    path = os.path.join(step.step_dir, "repair_timing.tcl")
    with open(path, "w") as f:
        f.write(text)
    return path


LEGAL = "source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl\n"
# swaps and moves legal cells for shorter wires
SHORTER = "improve_placement\noptimize_mirroring\ncheck_placement -verbose\n"


def improve(step, path):
    """a copy of a LibreLane script which looks for shorter wires once its cells are legal"""
    text = open(path).read()
    if text.count(LEGAL) != 1:
        raise ValueError(f"no legal placement in {path}")
    path = os.path.join(step.step_dir, "improve.tcl")
    with open(path, "w") as f:
        f.write(text.replace(LEGAL, LEGAL + SHORTER))
    return path


@Step.factory.register()
class PlaceShorter(OpenROAD.DetailedPlacement):
    id = "Project.PlaceShorter"
    name = "Detailed Placement With Shorter Wires"
    config_vars = OpenROAD.DetailedPlacement.config_vars + [
        Variable("IMPROVE_PLACED", bool, "Whether legal cells move once more for shorter wires.", default=False)]

    def get_script_path(self):
        path = super().get_script_path()
        return improve(self, path) if self.config["IMPROVE_PLACED"] else path


MARGIN = Variable("REPAIR_HOLD_SETUP_MARGIN", List[Decimal], "Setup slack that each pass of hold repair leaves.", units="ns",
                  default=[Decimal("0.5")])
SETUP = Variable("REPAIR_SETUP_MARGIN", List[Decimal], "Setup slack that each pass of setup repair is after, none for one pass.", units="ns",
                 default=[])

# all wires get new ways at the end of timing repair, and some edges get slow again
LAST = """estimate_parasitics -global_routing
log_cmd repair_design -verbose -slew_margin $::env(GRT_DESIGN_REPAIR_MAX_SLEW_PCT) -cap_margin $::env(GRT_DESIGN_REPAIR_MAX_CAP_PCT)
foreach margin $::env(REPAIR_LAST_SETUP_MARGIN) { log_cmd repair_timing -verbose -setup -setup_margin $margin -max_buffer_percent $::env(GRT_RESIZER_SETUP_MAX_BUFFER_PCT) }
foreach margin $::env(REPAIR_HOLD_SETUP_MARGIN) { log_cmd repair_timing -verbose -hold -setup_margin $margin -hold_margin $::env(REPAIR_LAST_HOLD_MARGIN) -max_buffer_percent $::env(GRT_RESIZER_HOLD_MAX_BUFFER_PCT) }
global_route -start_incremental -allow_congestion
source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
global_route -end_incremental -allow_congestion -verbose
write_guide $::env(STEP_DIR)/after_grt.guide
"""
THEIRS = [v for v in OpenROAD.RepairDesignPostGRT.config_vars if v.name.startswith("GRT_DESIGN_REPAIR_MAX_") and v.name.endswith(("SLEW_PCT", "CAP_PCT"))]


@Step.factory.register()
class RepairTiming(OpenROAD.ResizerTimingPostGRT):
    id = "Project.RepairTiming"
    name = "Repair Timing With a Setup Margin for Hold Repair"
    config_vars = OpenROAD.ResizerTimingPostGRT.config_vars + THEIRS + [
        MARGIN, SETUP, FANOUT, SHARE,
        Variable("REPAIR_LAST", int, "How often slow edges get repaired once all wires have their ways.", default=0),
        Variable("REPAIR_LAST_SETUP_MARGIN", List[Decimal], "Setup slack that each pass of such a last repair is after.", default=[], units="ns"),
        Variable("REPAIR_LAST_HOLD_MARGIN", Decimal, "Hold slack that such a last repair goes for.", default=Decimal("0.18"), units="ns")]

    def get_script_path(self):
        path = own_margin(self, super().get_script_path(), "GRT_RESIZER_SETUP_SLACK_MARGIN")
        if self.config["REPAIR_LAST"]:
            text = open(path).read()
            if text.count("\nwrite_views") != 1:
                raise ValueError(f"no place for a last repair in {path}")
            with open(path, "w") as f:
                f.write(text.replace("\nwrite_views", "\nset_dont_touch_objects\n" + LAST * self.config["REPAIR_LAST"] + "unset_dont_touch_objects\nwrite_views"))
        return path

    def run(self, state_in, **kwargs):
        if self.config["REPAIR_LAST"]:
            more_loads(self)
            below_limits(self)
        return super().run(state_in, **kwargs)


@Step.factory.register()
class RepairPlacedTiming(OpenROAD.ResizerTimingPostCTS):
    id = "Project.RepairPlacedTiming"
    name = "Repair Timing Before Routing With a Setup Margin for Hold Repair"
    config_vars = OpenROAD.ResizerTimingPostCTS.config_vars + [
        MARGIN, SETUP, Variable("IMPROVE_REPAIRED", bool, "Whether cells move for shorter wires once hold repair is done.", default=False)]

    def get_script_path(self):
        path = own_margin(self, super().get_script_path(), "PL_RESIZER_SETUP_SLACK_MARGIN")
        return improve(self, path) if self.config["IMPROVE_REPAIRED"] else path
