"""checks that our metal over a memory reaches only wires of its own kind inside that memory

layout checks see a memory as a closed box, so a short inside one would pass them all. this one reads metal of both

usage stripes.py CHIP.gds
"""

import collections
import sys

import klayout.db as db

METALS = {"Metal1": (8, 0), "Metal2": (10, 0), "Metal3": (30, 0), "Metal4": (50, 0)}
VIAS = [("Metal1", (19, 0), "Metal2"), ("Metal2", (29, 0), "Metal3"), ("Metal3", (49, 0), "Metal4")]
POWER = {"VPWR": {"VDD!", "VDDARRAY!"}, "VGND": {"VSS!"}}
RAILS = {"VDD!", "VDDARRAY!", "VSS!"}


def nets_of(chip, shapes):
    """nets made from metal and vias only, with names from labels"""
    nets = db.LayoutToNetlist(shapes)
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
    return nets, layer


def inside(polygon):
    """a point inside of a polygon"""
    return max(db.Region(polygon).decompose_trapezoids_to_region().each(), key=lambda p: p.area()).bbox().center()


def name_at(nets, layer, at):
    net = nets.probe_net(layer, at)
    return (net.name or f"no pin, {net.circuit().name} {net.cluster_id}") if net else "nothing"


def touches(ours, shapes, memory, place, box, shift=0):
    """counts pairs of a net of ours and a net inside a memory, wherever both have metal at one place"""
    (our_nets, our_layers), (its_nets, its_layers) = ours, memory
    pairs = collections.Counter()
    for metal in METALS:
        its = its_layers[metal].flatten().merged()
        for p in shapes[metal].interacting(db.Region(box)).each():
            here = db.Region(p.transformed(place.inverted()).moved(shift, 0))
            for piece in (its & here).merged().each():
                at = inside(piece)
                back = place * db.Point(at.x - shift, at.y)
                pairs[name_at(our_nets, our_layers[metal], back), name_at(its_nets, its_layers[metal], at)] += 1
    return pairs


def main(path):
    chip = db.Layout()
    chip.read(path)
    top = next(c for c in chip.top_cells() if c.name.startswith("tt_um"))
    memories = [i for i in top.each_inst() if i.cell.name.startswith("RM_IHPSG13_1P_") and "bm_bist" in i.cell.name]
    kinds = [i.cell.cell_index() for i in memories]

    def wires(layer):
        it = top.begin_shapes_rec(layer)
        it.unselect_cells(kinds)
        return it

    ours = nets_of(chip, wires(chip.layer(*METALS["Metal1"])))
    shapes = {name: db.Region(wires(chip.layer(*at))).merged() for name, at in METALS.items()}
    known = {i.cell.cell_index(): nets_of(chip, db.RecursiveShapeIterator(chip, i.cell, [])) for i in memories}
    print(f"{top.name}, {len(memories)} memories")
    bad = 0
    for inst in memories:
        memory = known[inst.cell.cell_index()]
        for shift in 0, 2800:
            pairs = touches(ours, shapes, memory, inst.trans, inst.bbox(), shift)
            owners = collections.defaultdict(set)
            for our, its in pairs:
                owners[its].add(our)
            wrong = [(our, its) for our, its in pairs if our in POWER and its not in POWER[our]
                     or our not in POWER and (its in RAILS or its.startswith("no ") or its == "nothing")]
            wrong += [(" and ".join(sorted(o)), its) for its, o in owners.items() if len(o) > 1]
            where = f"{inst.cell.name} at {inst.bbox().left * chip.dbu:.2f} {inst.bbox().bottom * chip.dbu:.2f}"
            print(f"{where}{f', wires moved by {shift * chip.dbu:.1f} um' if shift else ''}, {len(wrong)} wrong")
            for (our, its), n in pairs.items():
                if our in POWER:
                    print(f"    {our} meets {its} in {n} places")
            print(f"    {sum(our not in POWER for our, _ in pairs)} signal wires, each on one pin")
            for w in wrong[:6]:
                print("    wrong", *w)
            if shift == 0:
                bad += len(wrong)
                bad += not {("VPWR", "VDD!"), ("VPWR", "VDDARRAY!"), ("VGND", "VSS!")} <= set(pairs)
            else:
                bad += not wrong        # a check which misses this proves nothing
    print("FAIL" if bad else "PASS", bad, "faults")
    sys.exit(bad > 0)


if __name__ == "__main__":
    main(sys.argv[1])
