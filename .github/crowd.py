"""where wires crowd after global routing, and which nets are there

crowd.py x.odb prints a map with tracks too many in each field of 144 by 89 um, seen from above, then names of nets
"""

import collections
import os
import pathlib
import re
import subprocess
import sys

WIDE, HIGH = 1724.16 / 12, 710.64 / 8


def report(odb):
    here = pathlib.Path(odb).resolve().parent
    (here / "crowd.tcl").write_text(f"""read_db {pathlib.Path(odb).resolve()}
set found [[ord::get_db_block] findMarkerCategory "Global route"]
if {{ $found ne "NULL" }} {{ $found writeTR {here}/crowd.rpt }}
""")
    subprocess.run(["docker", "run", "--rm", "-v", f"{here}:{here}", "--user", f"{os.getuid()}",
                    "ghcr.io/librelane/librelane:3.1.0", "openroad", "-no_splash", "-exit", f"{here}/crowd.tcl"], check=True)
    return (here / "crowd.rpt").read_text()


def main(odb):
    text = report(odb)
    for way in "Horizontal", "Vertical":
        fields, names = collections.Counter(), collections.Counter()
        for part in text.split("violation type: ")[1:]:
            if not part.startswith(way):
                continue
            more = int(re.search(r"congestion:(\d+)", part)[1])
            x0, y0, x1, y1 = (float(n) for n in re.findall(r"-?\d+\.?\d*", part.split("bbox = ")[1])[:4])
            fields[int((x0 + x1) / 2 / WIDE), int((y0 + y1) / 2 / HIGH)] += more
            for net in set(re.findall(r"net:(\S+)", part)):
                names[re.sub(r"\d+", "#", net)] += more
        print(f"CROWD {way} {sum(fields.values())}")
        for y in reversed(range(8)):
            print("".join(f"{fields[x, y]:6}" for x in range(12)))
        print("  ".join(f"{net} {n}" for net, n in names.most_common(40)))


if __name__ == "__main__":
    main(sys.argv[1])
