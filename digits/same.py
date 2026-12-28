"""checks that number.py and chip.py work as web/number.js and programs/number.s do, node digits/same.mjs | python digits/same.py"""

import json
import os
import sys

import numpy as np

from chip import picked, read, zones
from number import dots, flat

if __name__ == "__main__":
    drawings = json.load(sys.stdin)
    m = read(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../programs/number.s"))
    rows = np.stack([dots(*flat(d["strokes"])) for d in drawings])
    sums = picked(zones(rows), m["units"]).astype(np.int64) @ (m["weights"] + 8).T + m["extra"]
    other = sum(a.tolist() != d["rows"] for a, d in zip(rows, drawings))
    wrong = sum(a.tolist() != d["sums"] for a, d in zip(sums, drawings))
    print(f"{len(drawings)} drawings, {other} with other dots, {wrong} with other sums")
    sys.exit(other + wrong > 0)
