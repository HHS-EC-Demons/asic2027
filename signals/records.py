# SPDX-License-Identifier: Apache-2.0
"""reads recordings of sigrok-dumps

python3 signals/records.py dumps          # one line for each recording, with rate, length and wire names
"""

import pathlib
import re
import sys
import zipfile

UNITS = {"": 1, "k": 1e3, "m": 1e6, "g": 1e9}


def hertz(text):
    m = re.match(r"([\d.]+)\s*([kmg]?)(hz)?$", text.strip(), re.I)
    return float(m[1]) * UNITS[m[2].lower()] if m else None


class Record:
    """one recording, with one byte or more for each sample"""

    def __init__(self, path):
        self.path = path
        self.zip = zipfile.ZipFile(path)
        self.rate, self.names, self.unit, self.file = None, {}, 1, None
        for line in self.zip.read("metadata").decode("utf-8", "replace").splitlines():
            key, _, value = (s.strip() for s in line.partition("="))
            if key == "samplerate":
                self.rate = hertz(value)
            elif re.match(r"probe\d+$", key):
                self.names[int(key[5:]) - 1] = value
            elif key == "unitsize":
                self.unit = int(value)
            elif key == "capturefile":
                self.file = value

    def parts(self):
        """names of data files in order of time"""
        found = [n for n in self.zip.namelist() if self.file and re.match(re.escape(self.file) + r"(-\d+)?$", n)]
        return sorted(found, key=lambda n: int(n[len(self.file) + 1:] or 0))

    def samples(self):
        return sum(self.zip.getinfo(n).file_size for n in self.parts()) // self.unit

    def data(self):
        return b"".join(self.zip.read(n) for n in self.parts())


def everything(root):
    for path in sorted(pathlib.Path(root).rglob("*.sr")):
        name = str(path.relative_to(root))
        try:
            yield name, Record(path)
        except (zipfile.BadZipFile, KeyError) as e:
            yield name, e


if __name__ == "__main__":
    for name, r in everything(sys.argv[1]):
        if isinstance(r, Exception):
            print(f"{name}|unreadable|{type(r).__name__}")
        else:
            wires = " ".join(f"{k}={v.replace(' ', '_')}" for k, v in sorted(r.names.items()))
            print(f"{name}|{r.rate and int(r.rate)}|{r.samples()}|{r.unit}|{wires}")
