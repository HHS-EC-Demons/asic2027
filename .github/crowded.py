# prints a map of where wires want more tracks than there are, run inside openroad
import os

from openroad import Design, Tech

tech = Tech()
design = Design(tech)
design.readDb(os.environ["ODB"])
block = design.getBlock()
um = block.getDbUnitsPerMicron()
grid = block.getGCellGrid()
xs, ys = grid.getGridX(), grid.getGridY()
W, H = 60, 24
for name in ("Metal2", "Metal3", "Metal4"):
    layer = design.getTech().getDB().getTech().findLayer(name)
    cells = [[0.0] * W for _ in range(H)]
    worst = []
    for i, x in enumerate(xs[:-1]):
        for j, y in enumerate(ys[:-1]):
            over = grid.getUsage(layer, i, j) - grid.getCapacity(layer, i, j)
            if over > 0:
                cells[j * H // len(ys)][i * W // len(xs)] += over
                worst.append((over, x / um, y / um))
    worst.sort(reverse=True)
    print(f"{name}: {len(worst)} crowded cells, {sum(w[0] for w in worst):.0f} over")
    print("  worst " + ", ".join(f"{o:.0f} at {x:.0f} {y:.0f}" for o, x, y in worst[:12]))
    for row in reversed(cells):
        print("  " + "".join("." if v <= 0 else str(min(9, len(str(int(v))) * 2 + (int(v) > 4))) for v in row))
