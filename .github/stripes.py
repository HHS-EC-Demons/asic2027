"""checks that metal drawn over a memory touches only power of its own kind inside that memory

layout checks see a memory as a closed box, so a short inside one would pass them all. this one reads metal of both

usage stripes.py CHIP.gds
"""

import collections
import sys

import klayout.db as db

METALS = {"Metal1": (8, 0), "Metal2": (10, 0), "Metal3": (30, 0), "Metal4": (50, 0)}
VIAS = [("Metal1", (19, 0), "Metal2"), ("Metal2", (29, 0), "Metal3"), ("Metal3", (49, 0), "Metal4")]
POWER = {"VPWR": {"VDD!", "VDDARRAY!"}, "VGND": {"VSS!"}}


def nets_of(chip, cell):
    """nets of one memory, made from metal and vias only"""
    nets = db.LayoutToNetlist(db.RecursiveShapeIterator(chip, cell, []))
    layer = {name: nets.make_layer(chip.layer(*at), name) for name, at in METALS.items()}
    for name, region in layer.items():
        nets.connect(region)
        for kind in 25, 2:
            nets.connect(region, nets.make_text_layer(chip.layer(METALS[name][0], kind), f"{name}.{kind}"))
    for low, at, high in VIAS:
        via = nets.make_layer(chip.layer(*at), f"via {low}")
        nets.connect(via)
        nets.connect(layer[low], via)
        nets.connect(via, layer[high])
    nets.extract_netlist()
    return nets, layer["Metal4"]


def touched(chip, cell, nets, metal, stripes, place, shift=0):
    """names of nets inside a memory under each stripe"""
    inside = db.Region(cell.begin_shapes_rec(chip.layer(*METALS["Metal4"]))).merged()
    out = []
    for name, stripe in stripes:
        here = db.Region(stripe.transformed(place.inverted()).moved(shift, 0))
        found = collections.Counter()
        for piece in (inside & here).merged().each():
            tile = next(iter(db.Region(piece).decompose_trapezoids_to_region().each())).bbox().center()
            net = nets.probe_net(metal, tile)
            found[net.expanded_name() if net else "no net"] += 1
        if found:
            out.append((name, stripe.bbox(), found))
    return out


def main(path):
    chip = db.Layout()
    chip.read(path)
    top = next(c for c in chip.top_cells() if c.name.startswith("tt_um"))
    memories = [i for i in top.each_inst() if i.cell.name.startswith("RM_IHPSG13_1P_") and "bm_bist" in i.cell.name]
    print(top.name, len(memories), "memories,", chip.dbu, "um a unit")
    own = {}
    for name, at in METALS.items():
        it = top.begin_shapes_rec(chip.layer(*at))
        it.unselect_cells([i.cell.cell_index() for i in memories])
        own[name] = db.Region(it).merged()
    labels = [(s.text.string, s.text.trans.disp.to_p()) for kind in (25, 2, 0) for s in top.shapes(chip.layer(50, kind)).each() if s.is_text()]
    print(len(labels), "labels on Metal4,", collections.Counter(t for t, _ in labels).most_common(4))
    bad = 0
    known = {}
    for inst in memories:
        cell, place = inst.cell, inst.trans
        box = inst.bbox()
        for name, region in own.items():
            area = (region & db.Region(box)).area() * chip.dbu**2
            print(f"{cell.name} at {box.left * chip.dbu:.2f} {box.bottom * chip.dbu:.2f}, {name} of ours over it {area:.1f} um2")
        stripes = []
        for p in (own["Metal4"].interacting(db.Region(box))).each():
            names = {t for t, at in labels if p.inside(at)}
            stripes.append(("+".join(sorted(names)) or "no label", p))
        if cell.name not in known:
            known[cell.name] = nets_of(chip, cell)
        nets, metal = known[cell.name]
        for shift in 0, 2800, 4200:
            count, wrong = collections.Counter(), []
            for name, at, found in touched(chip, cell, nets, metal, stripes, place, shift):
                kinds = frozenset(found)
                count[name, " and ".join(sorted(kinds))] += 1
                if any(not set(k.split(",")) <= POWER.get(name, set()) for k in kinds):
                    wrong.append((name, round(at.left * chip.dbu, 2), dict(found)))
            print(f"  stripes moved by {shift * chip.dbu:.1f} um, {len(stripes)} in all, {len(wrong)} touch something else")
            for (name, kinds), n in count.most_common(12):
                print(f"    {n} {name} touch {kinds}")
            for w in wrong[:6]:
                print("    wrong", *w)
            bad += len(wrong) if shift == 0 else 0
    print("FAIL" if bad else "PASS", bad, "stripes touch metal of another net")
    sys.exit(bad > 0)


if __name__ == "__main__":
    main(sys.argv[1])
