# SPDX-License-Identifier: Apache-2.0
"""reads recordings of sigrok-dumps"""

import pathlib
import re
import zipfile

import numpy

UNITS = {"": 1, "k": 1e3, "m": 1e6, "g": 1e9}


def hertz(text):
    m = re.match(r"([\d.]+)\s*([kmg]?)(hz)?$", text.strip(), re.I)
    return float(m[1]) * UNITS[m[2].lower()] if m else None


class Record:
    """one recording, with one byte or more for each sample"""

    def __init__(self, path):
        self.path = path
        self.rate, self.names, self.unit, file = None, {}, 1, None
        with zipfile.ZipFile(path) as z:
            for line in z.read("metadata").decode("utf-8", "replace").splitlines():
                key, _, value = (s.strip() for s in line.partition("="))
                if key == "samplerate":
                    self.rate = hertz(value)
                elif re.match(r"probe\d+$", key):
                    self.names[int(key[5:]) - 1] = value
                elif key == "unitsize":
                    self.unit = int(value)
                elif key == "capturefile":
                    file = value
            size = {i.filename: i.file_size for i in z.infolist()}
        parts = [n for n in size if file and re.match(re.escape(file) + r"(-\d+)?$", n)]
        self.parts = sorted(parts, key=lambda n: int(n[len(file) + 1:] or 0))       # in order of time
        self.samples = sum(size[n] for n in self.parts) // self.unit

    def raw(self):
        """samples of all wires, a piece at a time, one row of bytes for each"""
        with zipfile.ZipFile(self.path) as z:
            for name in self.parts:
                data = z.read(name)
                yield numpy.frombuffer(data[:len(data) // self.unit * self.unit], "u1").reshape(-1, self.unit)

    def window(self, channels, before, after):
        """levels of some wires as bits 0 and up, from a moment before a first change, times in seconds"""
        lead, most = int(before * self.rate), int((before + after) * self.rate)
        parts, size, moving, tail = [], 0, False, numpy.zeros(0, "u1")
        for raw in self.raw():
            now = numpy.zeros(len(raw), "u1")
            for i, at in enumerate(channels):
                now |= (raw[:, at // 8] >> at % 8 & 1) << i
            if not moving:
                now = numpy.concatenate([tail, now])
                other = numpy.flatnonzero(now != now[0]) if len(now) else []
                if not len(other):
                    tail = now[-lead - 1:]
                    continue
                moving, now = True, now[max(0, other[0] - lead):]
            parts.append(now)
            size += len(now)
            if size >= most:
                break
        return numpy.concatenate(parts)[:most] if parts else tail


def everything(root):
    for path in sorted(pathlib.Path(root).rglob("*.sr")):
        name = str(path.relative_to(root))
        try:
            yield name, Record(path)
        except (zipfile.BadZipFile, KeyError) as e:
            yield name, e
