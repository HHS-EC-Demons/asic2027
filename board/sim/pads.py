# SPDX-License-Identifier: Apache-2.0
"""a netlist from yosys with its pads, clock maker and flash clock as plain ports for a simulator

usage pads.py top netlist.json out.json pads.h
"""

import json
import sys
from fractions import Fraction

WIDE = 96       # ports pad_in, pad_out and pad_t always have this many bits
SKIP = {"clk100", "clk200_p", "clk200_n", "phy_clk"}
USED = ["rx", "tx", "pmod", "spare", "flash_cs", "flash_mosi", "flash_miso", "phy_mdc", "phy_mdio", "phy_rst_n",
        "ps2_clk", "ps2_data", "led"]
KEEP = {"RAM_MODE", "RAM_EXTENSION_A", "RAM_EXTENSION_B", "WRITE_MODE_A", "WRITE_MODE_B", "DOA_REG", "DOB_REG"}


def memory(cell, params, w):
    """leaves what bram.v knows, and stops if that is not enough"""
    for k in list(params):
        v = str(params[k])
        if k.startswith(("READ_WIDTH", "WRITE_WIDTH")):
            assert int(v, 2) in (0, 9, 18, 36, 72), f"{cell} has {k} {v}"
        elif k.startswith("SRVAL"):
            pin = {"A": "RSTRAMARSTRAM", "B": "RSTRAMB"}[k[-1]]
            assert "1" not in v or w.get(pin, "0") == "0", f"{cell} resets to other words than 0"
            del params[k]
        elif k not in KEEP:
            assert "1" not in v, f"{cell} has {k} {v}"      # among these are its first words
            del params[k]


def turns(cell):
    """edges of a clock maker's first clock for each one of its input"""
    p = {k: int(str(v), 2) for k, v in cell["parameters"].items() if k in ("CLKFBOUT_MULT", "DIVCLK_DIVIDE", "CLKOUT0_DIVIDE")}
    return Fraction(p["CLKFBOUT_MULT"], p["DIVCLK_DIVIDE"] * p["CLKOUT0_DIVIDE"])


def main():
    name, source, target, header = sys.argv[1:]
    with open(source) as f:
        top = json.load(f)["modules"][name]
    pads, number = [], {}
    for port, p in top["ports"].items():
        if port not in SKIP:
            for i, bit in enumerate(p["bits"]):
                number[bit] = len(pads)
                pads.append((port, i))
    pads.append(("flash_clk", 0))
    fresh = 1 + max(b for c in top["cells"].values() for bits in c["connections"].values()
                    for b in bits if isinstance(b, int))
    fresh = max(fresh, 1 + max(b for p in top["ports"].values() for b in p["bits"] if isinstance(b, int)))
    into = list(range(fresh + 1, fresh + 1 + WIDE))
    out, off = ["0"] * WIDE, ["1"] * WIDE
    clocks, rates = {}, {}
    for cell, c in list(top["cells"].items()):
        kind = c["type"]
        w = {k: v[0] for k, v in c["connections"].items() if v}
        pad = number.get(w.get({"IBUF": "I", "OBUF": "O", "OBUFT": "O", "IOBUF": "IO"}.get(kind)))
        if kind == "STARTUPE2":
            pad = len(pads) - 1
            out[pad], off[pad] = w["USRCCLKO"], w["USRCCLKTS"]
        elif kind == "PLLE2_BASE":
            clk = "clkb" if cell.endswith("pllb") else "clk"        # a second copy of our chip has a clock of its own
            clocks |= {clk: w["CLKOUT0"], **({"clk50": w.get("CLKOUT1", fresh), "locked": w["LOCKED"]} if clk == "clk" else {})}
            rates[clk] = turns(c)
        elif kind in ("IBUF", "IBUFDS", "OBUF", "OBUFT", "IOBUF"):
            if pad is not None:
                if kind != "IBUF":
                    out[pad], off[pad] = w["I"], w.get("T", "0")
                if kind in ("IBUF", "IOBUF"):
                    into[pad] = w["O"]
        else:
            if kind.startswith("LUT") and kind[3:].isdigit():   # a table yosys writes as one shift
                n = int(kind[3:])
                c["type"] = "$lut"
                c["parameters"] = {"WIDTH": f"{n:032b}", "LUT": c["parameters"]["INIT"]}
                c["connections"] = {"A": [w[f"I{i}"] for i in range(n)], "Y": [w["O"]]}
                c["port_directions"] = {"A": "input", "Y": "output"}
            if kind.startswith("RAMB"):
                memory(cell, c["parameters"], w)
            continue
        del top["cells"][cell]
    top.pop("netnames")
    top["ports"] = {k: {"direction": "input", "bits": [v]} for k, v in clocks.items()}
    top["ports"]["pad_in"] = {"direction": "input", "bits": into}
    top["ports"]["pad_out"] = {"direction": "output", "bits": out}
    top["ports"]["pad_t"] = {"direction": "output", "bits": off}
    with open(target, "w") as f:
        json.dump({"creator": "pads.py", "modules": {name: top}}, f)
    with open(header, "w") as f:
        f.write(f"// written by pads.py\nstatic const int PADS = {len(pads)};\n")
        if "clkb" in rates:
            share = rates["clkb"] / rates["clk"]
            f.write(f"#define SECOND {share.numerator}, {share.denominator}\n")
        for i, (port, bit) in enumerate(pads):
            f.write(f"// pad {i} {port}{f'[{bit}]' if pads.count((port, 1)) else ''}\n")
        first = {port: i for i, (port, bit) in enumerate(pads) if bit == 0}
        for port in [*USED, "flash_clk"]:
            f.write(f"static const int P_{port} = {first.get(port, -1)};\n")
    print(f"{len(pads)} pads, {len(top['cells'])} cells left")


if __name__ == "__main__":
    main()
