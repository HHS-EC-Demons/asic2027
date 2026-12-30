#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""a network device of linux whose cable ends in our simulated chip, where eth.s answers arp and ping

sudo ip netns add lab                   # a network of its own, since yours may use 10.0.0.x too
sudo ip netns exec lab python3 partners/network.py &        # chip0 has address 10.0.0.1 and our chip 10.0.0.2
sudo ip netns exec lab ping 10.0.0.2

one frame goes at a time here, so none ever crash, and ethernet/ plays crashes
"""

import fcntl
import math
import os
import random
import struct
import subprocess
import sys

from piped import CLOCK, Chip

from bits import to_bits                # of test/, since piped.py adds this folder
from eth import PREAMBLE, hear, packet

NAME, TUNSETIFF, TAP = "chip0", 0x400454CA, 0x1002          # linux/if_tun.h, whole frames without a header of its own


def halves(body):
    """manchester code, low then high for a 1, and an end which stays high"""
    return [h for b in PREAMBLE + to_bits(body) for h in (1 - b, b)] + [1] * 6 + [0]


class Cable:
    """10base-t between linux and our chip, rd on ui0 and td on uo0 and uo1"""

    def __init__(self):
        self.chip, self.rnd = Chip(), random.Random(1)
        self.chip.start("eth", "answer")
        self.chip.wait(3000)

    def give(self, frame):
        """a sender up to 100 ppm off, whose edges stray by up to 3 ns"""
        c, spans, last, tick = self.chip, [], 0, 0
        half, begun = 50000 * (1 + self.rnd.uniform(-1e-4, 1e-4)), self.rnd.uniform(3000, 3000 + CLOCK)
        for i, v in enumerate(halves(packet(frame))):
            if v != last:
                at = math.ceil((begun + i * half + self.rnd.uniform(-3000, 3000)) / CLOCK)
                spans.append((at - tick, c.ui & ~1 | last, c.uio, c.held))
                last, tick = v, at
        c.run(spans)

    def take(self):
        """frames which our chip sends until it rests, none if nothing comes for 0.5 ms"""
        c, begun, busy = self.chip, self.chip.now, 0
        c.since(begun)
        while c.now - begun < 30000 or c.now - busy < 1000:
            c.wait(1000)
            moves = [at for at, uo, _, _ in c.log if at > begun and uo >> 1 & 1]       # a link pulse leaves td- low
            busy = moves[-1] if moves else busy
            if moves and c.now - busy > 1000:
                break
        heard, _ = hear([(at * CLOCK, (uo & 1) - (uo >> 1 & 1)) for at, uo, _, _ in c.log] + [(c.now * CLOCK, 0)])
        for _, _, b in heard:
            assert packet(b[:-4]) == b, "our chip sent a wrong check sequence"
        return [bytes(b[:-4]) for _, _, b in heard]


def tell(frame):
    kind = {b"\x08\x06": "arp", b"\x08\x00": "ip", b"\x86\xdd": "ip 6"}.get(frame[12:14], frame[12:14].hex())
    return f"{kind} {len(frame)} bytes"


def main():
    tap = os.open("/dev/net/tun", os.O_RDWR)
    fcntl.ioctl(tap, TUNSETIFF, struct.pack("16sH22x", NAME.encode(), TAP))
    for words in f"addr add 10.0.0.1/24 dev {NAME}", f"link set {NAME} up":
        subprocess.run(["ip", *words.split()], check=True)
    cable = Cable()
    print("our chip listens", flush=True)
    while True:
        frame = os.read(tap, 2000)
        cable.give(frame)
        back = cable.take()
        for one in back:
            os.write(tap, one)
        c = cable.chip
        print(f"{c.now * CLOCK / 1e9:.3f} ms, linux sent {tell(frame)}, our chip {', '.join(map(tell, back)) or 'nothing'}, "
              f"late {c.late()}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
