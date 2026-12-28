# SPDX-License-Identifier: Apache-2.0
"""which wire carries what in a recording, taken from test lists of sigrok-test and never from us

python3 signals/truth.py sigrok-test          # recording, decoder, wires and options
"""

import pathlib
import sys

KINDS = ("channel", "option", "initial_pin")


def decoder(words):
    """name, wires and options of one protocol-decoder line"""
    name, kind, found = words[0], None, {k: {} for k in KINDS}
    for w in words[1:]:
        if w in KINDS:
            kind = w
        elif kind and "=" in w:
            key, value = w.split("=", 1)
            found[kind][key] = int(value) if kind == "channel" else value
    return name, found["channel"], found["option"]


def listed(root):
    """first test of each recording and decoder, as path to a list of (decoder, wires, options)"""
    said = {}
    for conf in sorted(pathlib.Path(root).glob("decoder/test/*/test.conf")):
        first = None
        for line in conf.read_text().splitlines():
            words = line.split()
            if not words or words[0].startswith("#"):
                continue
            if words[0] == "test":
                first = None
            elif words[0] == "protocol-decoder" and not first:
                first = decoder(words[1:])      # later ones read what this one gives
            elif words[0] == "input" and first:
                known = said.setdefault(words[1], [])
                if first[0] not in [k[0] for k in known]:
                    known.append(first)
    return said


if __name__ == "__main__":
    for path, found in sorted(listed(sys.argv[1]).items()):
        for name, wires, options in found:
            print(path, name, " ".join(f"{k}={v}" for k, v in wires.items()), "|",
                  " ".join(f"{k}={v}" for k, v in options.items()))
