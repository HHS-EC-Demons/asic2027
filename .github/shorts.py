# prints where wiring errors are, from the newest router report
import collections
import pathlib
import re
import sys

W, H, DX, DY = 72, 24, 1724.16, 710.64
files = [p for p in pathlib.Path(sys.argv[1]).rglob("*.drc*") if p.suffix not in (".lyrdb", ".xml")]
if not files:
    sys.exit("no router report found")
path = max(files, key=lambda p: p.stat().st_mtime)
print("report", path.name)
kind, nets = "", []
maps = collections.defaultdict(lambda: [[0] * W for _ in range(H)])
kinds, blame = collections.Counter(), collections.Counter()
for line in path.read_text().splitlines():
    line = line.strip()
    if line.startswith("violation type:"):
        kind = line.split(":", 1)[1].strip()
    elif line.startswith("srcs:"):
        nets = re.findall(r"(\w+):(\S+)", line[5:])
    elif line.startswith("bbox"):
        x, y = map(float, re.findall(r"-?\d+(?:\.\d+)?", line)[:2])
        layer = line.rsplit(" ", 1)[1]
        kinds[layer, kind] += 1
        maps[layer][min(H - 1, int(y / DY * H))][min(W - 1, int(x / DX * W))] += 1
        for what, name in nets:
            group = re.sub(r"\d+", "#", name) if what == "net" else what
            blame[group if what != "net" or not group.startswith("_") else "gate output"] += 1
for (layer, kind), n in kinds.most_common():
    print(f"{layer:8} {kind:16} {n}")
for layer in sorted(maps):
    print(layer, "errors for each 24 x 30 um, 1 to 9 or # for 10 and up")
    for row in reversed(maps[layer]):
        print("  " + "".join("." if v == 0 else str(v) if v < 10 else "#" for v in row))
print("nets in errors")
for name, n in blame.most_common(40):
    print(f"{n:6} {name}")
