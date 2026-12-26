"""
LibreLane plugin: place cells with a higher cost for sideways distance.

Only Metal3 runs sideways while Metal2 and Metal4 run up and down, and a
placer counts both directions alike. This step stretches cells and die
sideways, places cells there, then maps every position back (place_across.tcl).
"""
import os
import re
from decimal import Decimal

from librelane.common import TclUtils
from librelane.config import Variable
from librelane.state import DesignFormat
from librelane.steps import OpenROAD, Step

HERE = os.path.dirname(os.path.abspath(__file__))
NUM = r"-?\d+(?:\.\d+)?"


def stretch_lef(text, k):
    def um(x):
        return f"{round(float(x) * k * 200) / 200:.3f}"  # 5 nm grid

    text = re.sub(rf"\bSIZE\s+({NUM})\s+BY\b", lambda m: f"SIZE {um(m[1])} BY", text)
    text = re.sub(
        rf"\b(ORIGIN|FOREIGN\s+\S+)\s+({NUM})\s+({NUM})",
        lambda m: f"{m[1]} {um(m[2])} {m[3]}",
        text,
    )

    def shape(m):
        return m[1] + " ".join(v if i % 2 else um(v) for i, v in enumerate(m[2].split())) + " ;"

    return re.sub(rf"\b((?:RECT|POLYGON)\s+)((?:{NUM}\s+)+);", shape, text)


def stretch_def(text, k):
    def nm(x):
        return str(round(int(x) * k))

    for part in ("VIAS", "SPECIALNETS", "NONDEFAULTRULES"):
        text = re.sub(rf"(?ms)^\s*{part} \d+ ;.*?^\s*END {part}\b", "", text)
    head, nets, tail = re.split(r"(?m)^(NETS \d+ ;)", text)
    head = re.sub(r"\( (-?\d+) (-?\d+) \)", lambda m: f"( {nm(m[1])} {m[2]} )", head)
    head = re.sub(
        r"(?m)^(ROW \S+ \S+ )(-?\d+)( -?\d+ \S+ DO \d+ BY \d+ STEP )(\d+)",
        lambda m: m[1] + nm(m[2]) + m[3] + nm(m[4]),
        head,
    )
    head = re.sub(
        r"(?m)^((?:TRACKS|GCELLGRID) X )(-?\d+)( DO \d+ STEP )(\d+)",
        lambda m: m[1] + nm(m[2]) + m[3] + nm(m[4]),
        head,
    )
    return head + nets + tail


@Step.factory.register()
class PlaceAcross(OpenROAD.GlobalPlacement):
    id = "Project.PlaceAcross"
    name = "Global Placement With Costly Sideways Wires"

    inputs = OpenROAD.GlobalPlacement.inputs + [DesignFormat.DEF]

    config_vars = OpenROAD.GlobalPlacement.config_vars + [
        Variable("PL_ACROSS_WEIGHT", Decimal, "Cost of a sideways micron next to one up or down.", default=Decimal("1.5")),
    ]

    def get_script_path(self):
        return os.path.join(HERE, "place_across.tcl")

    def run(self, state_in, **kwargs):
        k = float(self.config["PL_ACROSS_WEIGHT"])
        lefs = list(self.config["CELL_LEFS"]) + list(self.config["EXTRA_LEFS"] or [])
        lefs += self.toolbox.get_macro_views(self.config, DesignFormat.LEF)
        wide = []
        for i, path in enumerate(lefs):
            wide.append(os.path.join(self.step_dir, f"wide{i}.lef"))
            with open(wide[-1], "w") as f:
                f.write(stretch_lef(open(path).read(), k))
        with open(os.path.join(self.step_dir, "wide.def"), "w") as f:
            f.write(stretch_def(open(state_in[DesignFormat.DEF]).read(), k))
        kwargs, env = self.extract_env(kwargs)
        env["_WIDE_LEFS"] = TclUtils.join(wide)
        env["_WIDE_WEIGHT"] = str(k)
        env["_WIDE_SCRIPT"] = os.path.join(HERE, "place_wide.tcl")
        return super().run(state_in, env=env, **kwargs)
