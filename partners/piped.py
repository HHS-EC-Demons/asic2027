# SPDX-License-Identifier: Apache-2.0
"""our simulated chip behind a pipe, and a host on its SPI port, for scripts which join it with other software"""

import os
import random
import struct
import subprocess
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path[:0] = [os.path.join(ROOT, "tools"), os.path.join(ROOT, "test")]
import asm  # noqa: E402
import join  # noqa: E402

CLOCK = 1e12 / 60e6         # ps


class Chip:
    """ui and uio are levels outside, held has a bit for each uio which somebody outside drives"""

    def __init__(self, path=None):
        path = path or os.environ.get("CHIP") or os.path.join(ROOT, "partners", "obj", "chip")
        self.pipe = subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.ui, self.uio, self.held = 0x20, 0xFF, 0
        self.now = self.clashes = 0
        self.log = [(0, 0, 0, 0)]                   # clock, uo, uio_out and uio_oe after each change
        rnd = random.Random(1)
        self.write(0, [rnd.getrandbits(16) for _ in range(512)])        # nothing sets a memory at power on

    def run(self, spans):
        """plays (clocks, ui, uio, held) by turns"""
        spans = [s for s in spans if s[0]]
        self.pipe.stdin.write(struct.pack("<I", len(spans)) + b"".join(struct.pack("<IBBBx", *s) for s in spans))
        self.pipe.stdin.flush()
        n, = struct.unpack("<I", self.pipe.stdout.read(4))
        for at, uo, out, oe, clash in struct.iter_unpack("<IBBBB", self.pipe.stdout.read(8 * n)):
            self.log.append((self.now + at, uo, out, oe))
            self.clashes += clash > 0
        self.now += sum(s[0] for s in spans)

    def wait(self, clocks):
        self.run([(clocks, self.ui, self.uio, self.held)])

    def since(self, clock):
        """its outputs at this clock and each change after, older ones are forgotten"""
        while len(self.log) > 1 and self.log[1][0] <= clock:
            self.log.pop(0)
        return self.log

    # ---- host port, docs/isa.md tells its commands
    def frame(self, data, read=0):
        """bytes go in at an eighth of our clock, then so many words come back, None for each one which was not there"""
        spans, begun, data = [], self.now, bytes(data)

        def pins(clocks, cs, mosi, sck):
            spans.append((clocks, self.ui & 31 | cs << 5 | mosi << 6 | sck << 7, self.uio, self.held))

        pins(8, 0, 0, 0)
        for byte in data + bytes(3 * read):
            for i in reversed(range(8)):
                pins(4, 0, byte >> i & 1, 0)
                pins(4, 0, byte >> i & 1, 1)
        pins(8, 0, 0, 0)
        pins(16, 1, 0, 0)
        self.run(spans)
        log, at, bits = self.log, 0, []
        for k in range(8 * (len(data) + 3 * read)):
            rise = begun + 8 + 8 * k + 4
            while at + 1 < len(log) and log[at + 1][0] <= rise:
                at += 1
            bits.append(log[at][1] >> 7)
        back = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(8 * len(data), len(bits), 8)]
        return [back[i + 1] << 8 | back[i + 2] if back[i] == 1 else None for i in range(0, len(back), 3)]

    def send(self, head, words):
        self.frame(bytes(head) + b"".join((w & 0xFFFF).to_bytes(2, "big") for w in words))

    def write(self, addr, words):
        self.send([0x20, addr >> 8, addr & 255], words)

    def read(self, addr, n=1):
        return self.frame([0x30, addr >> 8, addr & 255], n)

    def push(self, q, words):
        self.send([0x40 | q], words)

    def pull(self, q, n=16):
        return [w for w in self.frame([0x50 | q], n) if w is not None]

    def polynomial(self, slot, value):
        self.send([0xA0, 0, 2 * slot], [value & 0xFFFF, value >> 16])

    def late(self):
        return self.frame([0x80], 3)[2]

    def start(self, name, *labels, **defs):
        """loads a program or a plan and starts it at some of its labels, or at its top, PLANT="old > new" plants a fault in it"""
        plan = os.path.exists(os.path.join(ROOT, "programs", name + ".txt"))
        with open(os.path.join(ROOT, "programs", name + (".txt" if plan else ".s"))) as f:
            text = join.source(join.plan(f.read())) if plan else f.read()
        if "PLANT" in os.environ:
            old, new = os.environ["PLANT"].split(" > ")
            assert text.count(old) == 1, f"{old} stands {text.count(old)} times in {name}"
            text = text.replace(old, new)
        prog = asm.assemble(text, name, defs)
        self.send([0x10, 0, 0], [half for word in prog.code for half in (word & 0xFFFF, word >> 16)])
        for at, word in prog.data.items():
            self.write(at, [word])
        for at in [prog.labels[one] for one in labels] or prog.starts.values() or [0]:
            self.send([0x60], [at])
        return prog
