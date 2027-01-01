"""
LibreLane plugin: feed clock gates of a slot from one clock gate of that slot.

Synthesis gives each wide register a clock gate of its own, all on one clock,
so 11 gates of each slot see a clock even while that slot rests. No register of
a slot changes unless its signal `awake` is high, so this step adds one gate on
`awake` for each slot and moves others of that slot behind it.
"""
import collections
import os
import re

from librelane.common import Path
from librelane.state import DesignFormat
from librelane.steps import Step

GATE = "sg13cmos5l_lgcp_1"
# which slot drives a net, by how wide its share of a bus is
BUSES = {"u_core.ctxs": 172, "u_core.dw_idx": 5, "u_core.cw_idx": 5, "u_core.pcs": 9}


def slot_of(net):
    net = net.strip().lstrip("\\")
    if m := re.match(r"u_core\.slot\[(\d+)\]\.t\.", net):
        return int(m[1])
    if (m := re.fullmatch(r"(\S+)\s*\[(\d+)\]", net)) and m[1] in BUSES:
        return int(m[2]) // BUSES[m[1]]
    return None


def nest(text):
    top = text.index("module tt_um_hhs_asic2027")       # others hold nets of equal names
    text, others = text[top:], text[:top]
    cells = list(re.finditer(r"^  (\\?\S+)\s+(\\\S+ |\S+)\s*\(\n(.*?)^  \);", text, re.M | re.S))
    wake, behind, gates = {}, collections.defaultdict(set), {}
    for cell in cells:
        pins = dict(re.findall(r"\.(\w+)\(\s*(.*?)\s*\)(?:,|\n)", cell[3], re.S))
        if m := re.fullmatch(r"\\u_core\.slot\[(\d+)\]\.t\.u_small ", cell[2]):
            wake[int(m[1])] = pins["en"]
        elif cell[1] == GATE:
            gates[pins["GCLK"]] = cell, pins
        elif "dfrbp" in cell[1]:
            behind[pins["CLK"]].add(slot_of(pins.get("Q") or pins["Q_N"]))
    if not wake:
        raise ValueError("no slot has a signal to wake it")
    moved, edits = collections.Counter(), []
    for clock, (cell, pins) in gates.items():
        slots = behind[clock] - {None}
        if len(slots) == 1 and pins["CLK"] == "clk":
            slot = slots.pop()
            moved[slot] += 1
            edits.append((cell.start(3), cell.end(3), cell[3].replace(".CLK(clk)", f".CLK(nest_clk_{slot})")))
    for start, end, new in sorted(edits, reverse=True):
        text = text[:start] + new + text[end:]
    new = "".join(f"  wire nest_clk_{slot};\n  {GATE} nest_{slot} (\n    .CLK(clk),\n    .GATE({net} ),\n    .GCLK(nest_clk_{slot})\n  );\n"
                  for slot, net in sorted(wake.items()))
    at = text.index("endmodule")
    return others + text[:at] + new + text[at:], moved


@Step.factory.register()
class NestClocks(Step):
    id = "Project.NestClocks"
    name = "One Clock Gate in Front of Those of Each Slot"
    inputs = [DesignFormat.NETLIST]
    outputs = [DesignFormat.NETLIST]

    def run(self, state_in, **kwargs):
        text, moved = nest(open(state_in[DesignFormat.NETLIST]).read())
        print("clock gates behind another one, by slot", dict(sorted(moved.items())))
        path = os.path.join(self.step_dir, f"{self.config['DESIGN_NAME']}.nl.v")
        with open(path, "w") as f:
            f.write(text)
        return {DesignFormat.NETLIST: Path(path)}, {}
