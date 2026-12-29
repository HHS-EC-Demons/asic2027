"""writes web/read.js, which holds what our chip on a real board said to 14 drawings, and one line of web/index.html

usage  python3 web/read.py docs/bench/<raw log>
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
LINE = re.compile(r"\[digits\] digits (.+) at (\d+) on wire (\d) said (\w+) (right|wrong)")
HEAD = """// written by web/read.py from {name}, line 1 of this raw log says HARDWARE
// 14 drawings as this board got these, 16 rows of 16 dots in hex, and what our chip there said, 10 for no digit and null for no answer
const ALL = [
{rows}
];

export const READ = ALL.map(([hex, said, right]) => ({{ bytes: Uint8Array.from(hex.match(/../g), (v) => parseInt(v, 16)), said, right }}));
const RIGHT = READ.filter(({{ right }}) => right).length;
export const SCORE = RIGHT === READ.length ? `all ${{RIGHT}}` : `${{RIGHT}} of ${{READ.length}}`;
"""


def main(log):
    checks = (HERE / "board" / "checks.py").read_text()
    drawings = re.search(r'DIGITS = """\n(.*?)"""', checks, re.S).group(1).split("\n")
    names = [*"0123456789", *re.findall(r'"([a-z ]+)"', re.search(r"DRAWN = \[(.*)\]", checks).group(1))]
    first, *lines = Path(log).read_text().splitlines()
    if "HARDWARE" not in first:
        sys.exit(f"{log} is no run on hardware, so nothing was written, choose a raw log whose line 1 says HARDWARE")
    said = {m[1]: (m[4], m[5]) for m in map(LINE.search, lines) if m}
    if set(said) != set(names):
        sys.exit(f"{log} holds {len(said)} of {len(names)} drawings, so nothing was written, choose a raw log of a whole run")
    rows = [f'  ["{hexes.replace(" ", "")}", {"null" if said[name][0] == "None" else said[name][0]}, {str(said[name][1] == "right").lower()}],'
            for name, hexes in zip(names, drawings)]
    (HERE / "web" / "read.js").write_text(HEAD.format(name=Path(log).name, rows="\n".join(rows)))
    right, page = sum(way == "right" for _, way in said.values()), HERE / "web" / "index.html"
    score = f"all {right}" if right == len(said) else f"{right} of {len(said)}"
    page.write_text(re.sub(r"read (all \d+|\d+ of \d+) drawings", f"read {score} drawings", page.read_text()))
    print(f"wrote web/read.js and web/index.html, {right} of {len(said)} drawings right")


if len(sys.argv) != 2:
    sys.exit(__doc__)
main(sys.argv[1])
