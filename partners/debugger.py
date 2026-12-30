#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""OpenOCD, a stock debugger, finds two of our simulated chips on one jtag chain and works with both

python3 partners/debugger.py
Its driver remote_bitbang sends a letter for each change of a pin, and this script only puts these levels on wires.
"""

import random
import re
import socket
import subprocess
import sys

from piped import Chip

TMS, TDI, TDO, TCK = range(4)                   # wires on uio
IDS = 0x4BA09477, 0x20275043                    # of a chip next to tdi of our debugger, and of one next to its tdo
DATA, BYPASS = 8, 15                            # instructions of jtag_tap


class Chain:
    def __init__(self):
        self.chips, self.tdo = [Chip(), Chip()], [1, 1]
        for chip, ident in zip(self.chips, IDS):
            chip.uio, chip.held = 1 << TMS | 1 << TDI, 1 << TMS | 1 << TDI | 1 << TCK
            chip.start("jtag_tap", ID_LOW=ident & 0xFFFF, ID_HIGH=ident >> 16)
            chip.wait(600)

    def put(self, tck, tms, tdi):
        """levels for 0.5 us, a first chip's tdo is a second chip's tdi"""
        for _ in range(2):
            for chip, data in zip(self.chips, (tdi, self.tdo[0])):
                chip.uio = tms << TMS | data << TDI | tck << TCK
                chip.wait(15)
                chip.since(chip.now)
            self.tdo = [out >> TDO & 1 if on >> TDO & 1 else 1 for _, _, out, on in (chip.log[-1] for chip in self.chips)]

    def letter(self, c):
        """gives a level for R, which asks for tdo"""
        if c in "01234567":
            self.put(int(c) >> 2, int(c) >> 1 & 1, int(c) & 1)
        return self.tdo[1] if c == "R" else None


def openocd(chain, *commands):
    """what openocd says while it works on this chain"""
    with socket.create_server(("127.0.0.1", 0)) as door:
        door.settimeout(20)
        words = ("adapter driver remote_bitbang", "remote_bitbang host 127.0.0.1", f"remote_bitbang port {door.getsockname()[1]}",
                 "transport select jtag", *commands, "shutdown")
        ocd = subprocess.Popen(["openocd", *[w for c in words for w in ("-c", c)]], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            wire = door.accept()[0]
            while got := wire.recv(4096).decode():
                back = [chain.letter(c) for c in got]
                wire.sendall(b"".join(b"%d" % v for v in back if v is not None))
                if "Q" in got:
                    break
            wire.close()
            return ocd.communicate(timeout=20)[0]
        finally:
            ocd.kill()


def main():
    rnd, chain = random.Random(1149), Chain()
    said = openocd(chain, "init")               # it knows neither how many parts there are nor what these are
    print(said)
    found = re.findall(r"use \"jtag newtap \w+ tap -irlen (\d+) -expected-id 0x([0-9a-f]+)\"", said)
    assert found == [("4", f"{ident:08x}") for ident in reversed(IDS)], f"openocd found {found}"

    hold = [rnd.getrandbits(32) for _ in IDS]   # what a register of each chip holds, first of all by our host
    for chip, v in zip(chain.chips, hold):
        chip.write(0, [v & 0xFFFF, v >> 16])
    scans, want = [], []
    for _ in range(40):
        one, v = rnd.randrange(2), rnd.getrandbits(32)
        scans += [f"irscan part{one}.tap {DATA}", f'echo "back [drscan part{one}.tap 32 {v:#x}]"']
        want.append(hold[one])
        hold[one] = v
        n = rnd.randrange(2, 32)
        v = rnd.getrandbits(n)
        scans += [f"irscan part{one}.tap {BYPASS}", f'echo "back [drscan part{one}.tap {n} {v:#x}]"']
        want.append(v << 2 & (1 << n) - 1)      # each chip takes one bit in bypass
    said = openocd(chain, *[f"jtag newtap part{i} tap -irlen 4 -expected-id {IDS[i]:#x}" for i in (1, 0)], "init", *scans)
    back = [int(v, 16) for v in re.findall(r"^back ([0-9a-f]+)$", said, re.M)]
    wrong = sum(a != b for a, b in zip(back, want))
    print(f"openocd made {len(back)} of {len(want)} scans, {wrong} wrong")
    if wrong or len(back) != len(want):
        print(said)
    ours = [low | high << 16 for low, high in (chip.read(0, 2) for chip in chain.chips)]
    late, apart = [chip.late() for chip in chain.chips], sum(chip.clashes for chip in chain.chips)
    print(f"a host finds {ours[0]:08x} and {ours[1]:08x}, openocd left {hold[0]:08x} and {hold[1]:08x}, late {late}, wires driven apart {apart}")
    return bool(wrong or len(back) != len(want) or ours != hold or any(late) or apart)


if __name__ == "__main__":
    sys.exit(main())
