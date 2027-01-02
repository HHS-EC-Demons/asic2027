"""says whether two finished layouts are one chip, same.py FOLDER FOLDER

Gates, pins, shapes and loads of wires have to be equal. Dates inside a file may differ, since each build writes its own.
"""

import hashlib
import pathlib
import re
import struct
import sys

DATES = 1, 5            # a library and each of its cells begin with such a record


def shapes(data):
    """a gds file without its dates"""
    out, at = hashlib.sha256(), 0
    while at + 4 <= len(data):
        size, kind = struct.unpack_from(">HB", data, at)
        if size < 4:    # zeros after a last record
            break
        out.update(data[at:at + (4 if kind in DATES else size)])
        at += size
    return out.hexdigest()


def files(folder):
    """a hash for each file of a layout which says what this chip is"""
    found = {}
    for path in sorted(pathlib.Path(folder).rglob("*")):
        if path.suffix in (".gds", ".lef", ".v", ".spef"):
            data = path.read_bytes()
            text = re.sub(rb'(?m)^\*DATE .*$', b"", data) if path.suffix == ".spef" else data
            found[path.name] = shapes(data) if path.suffix == ".gds" else hashlib.sha256(text).hexdigest()
            print(f"{folder} {path.name} {len(data)} bytes {found[path.name]}")
    return found


one, two = map(files, sys.argv[1:3])
kinds = {pathlib.Path(n).suffix for n in one}
if not {".gds", ".v"} <= kinds:
    sys.exit(f"no gates or no shapes in {sys.argv[1]}")
other = [n for n in sorted(one.keys() | two.keys()) if one.get(n) != two.get(n)]
if other:
    sys.exit(f"DIFFERENT in {', '.join(other)}")
print(f"SAME chip, {len(one)} of {len(one)} files equal")
