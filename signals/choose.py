# SPDX-License-Identifier: Apache-2.0
"""chooses recordings and says what is true about each one, by our rule in docs/signals.md

python3 signals/choose.py dumps sigrok-test
"""

import collections
import dataclasses
import re
import sys

import records
import truth

KINDS = {"uart": "uart", "spi": "spi", "i2c": "i2c", "usb_signalling": "usb", "jtag": "jtag", "swd": "swd",
         "ps2": "ps2", "can": "can"}
CLOCKS = {"spi": "clk", "i2c": "scl", "jtag": "tck", "swd": "swclk", "ps2": "clk"}
TOOLS = "counter timing jitter guess_bitrate pwm signature graycode parallel seven_segment".split()
NAMED = {
    "i2c": {"scl": r"\bscl\b", "sda": r"\bsda\b"},
    "jtag": {"tdi": "^tdi$", "tdo": "^tdo$", "tck": "^tck$", "tms": "^tms$"},
    "swd": {"swclk": "^swclk$", "swdio": "^swdio$"},
}
MADE = re.compile("generated|simulated|synthetic|nrf24l01-test-")


@dataclasses.dataclass
class Case:
    path: str
    kind: str           # one of nine names, or a name of another protocol
    decoder: str
    wires: dict         # channel of each role
    options: dict
    source: str         # what names its wires, a list entry, a neighbour's entry or own names

    def bits(self):
        """bits a second, for protocols without a clock wire"""
        if self.kind == "uart":
            return int(self.options.get("baudrate", 115200))
        if self.kind == "can":
            return int(self.options.get("nominal_bitrate", 1000000))
        if self.kind == "usb":
            return 1500000 if self.options.get("signalling") == "low-speed" else 12000000


def folder(path):
    return path.rpartition("/")[0]


def by_names(path, names):
    """wires which a recording names on its own"""
    kind = path.split("/")[0]
    wires = {}
    for role, pattern in NAMED.get(kind, {}).items():
        at = [i for i, name in names.items() if re.search(pattern, name, re.I)]
        if len(at) != 1:
            return None
        wires[role] = at[0]
    return (kind, wires, {}) if wires else None


def cases(dumps, tests, kinds=KINDS):
    """every recording whose wires are known, for these decoders and one other for each recording without any of these"""
    have = {name: r for name, r in records.everything(dumps) if not isinstance(r, Exception)}
    said = {path: uses for path, uses in truth.listed(tests).items() if path in have}
    found = []
    for path, uses in said.items():
        ours = [u for u in uses if u[0] in kinds]
        others = [u for u in uses if u[0] not in kinds and u[0] not in TOOLS]
        found += [(path, u, "list") for u in ours or others[:1]]
    near = collections.defaultdict(list)
    for path in sorted(said):
        near[folder(path)].append(path)
    for path in have.keys() - said.keys():
        names, uses = have[path].names, []
        for other in near[folder(path)]:
            uses = [u for u in said[other] if u[0] in kinds and have[other].names == names
                    and not any(names.get(at, "").isdigit() for at in u[1].values())]
            if uses:
                break
        own = by_names(path, names)
        found += [(path, u, "neighbour") for u in uses] or ([(path, own, "names")] if own else [])
    found = [Case(path, KINDS.get(u[0], u[0]), *u, source) for path, u, source in found if u[1]]
    return sorted(found, key=lambda c: (c.path, c.decoder))


if __name__ == "__main__":
    chosen = cases(*sys.argv[1:3])
    for c in chosen:
        print(c.path, c.kind, c.wires, c.options, c.source, "made" if MADE.search(c.path) else "")
    print(collections.Counter((c.kind if c.decoder in KINDS else "other", c.source) for c in chosen))
