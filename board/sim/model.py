# SPDX-License-Identifier: Apache-2.0
"""serial line and raspberry pi in simulation, for a board which world.cpp makes from a netlist"""

import subprocess

import line

KHZ = 30000


class World:
    """one running simulation"""

    def __init__(self, exe, wires):
        self.sim = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        for w in wires:
            self.do(*w)
        self.do("go")

    def do(self, *words):
        self.sim.stdin.write(" ".join(str(w) for w in words) + "\n")
        self.sim.stdin.flush()
        got = self.sim.stdout.readline().strip()
        if not got and self.sim.poll() is not None:
            raise line.Lost("simulation ended, look at its last lines")
        if got.startswith("unknown"):
            raise line.Lost(got)
        return got


def chicago(first, crossed=True):
    """wires between an arty and a raspberry pi of a public bench, first is pad of pmod pin 0

    two wires of socket JC are crossed there, and three of JA and JB are one wire each
    """
    ja, jb, jc = [8, 10, 9, 11, 19, 21, 20, 18], [7, 10, 9, 11, 26, 13, 3, 2], [16, 14, 15, 17, 4, 12, 5, 6]
    if crossed:
        jc[0], jc[1] = jc[1], jc[0]
    seen, out = {}, []
    for i, g in enumerate(ja + jb + jc):
        if g in seen:
            out.append(("join", seen[g], first + i))
        else:
            seen[g] = first + i
    return out + [("gpio", g, p) for g, p in seen.items()]


def adelaide(first):
    """two spare wires between an acorn and a raspberry pi 5 of another public bench"""
    return [("gpio", 3, first), ("gpio", 4, first + 1)]


def desk(first):
    """four jumper wires from socket JA to JB of a board with no raspberry pi"""
    return [("join", first + i, first + 8 + i) for i in range(4)]


class Port:
    """same methods as line.Port, time is simulated"""

    gap = 0.0003
    wait = 0.01
    rest = 0
    long = 0.05
    span = 0.005
    path = "simulation"

    def __init__(self, world):
        self.world = world

    def set(self, baud, bits=8, parity="N", stop=1):
        self.drain()
        self.world.do("set", KHZ * 1000 / baud, bits, parity, stop)

    def drain(self):
        self.world.do("drain")

    def write(self, data):
        if data:
            self.world.do("tx", bytes(data).hex())

    def read(self, n, wait):
        got = self.world.do("rx", n, round(wait * KHZ * 1000))
        return b"" if got == "-" else bytes.fromhex(got)

    def now(self):
        return int(self.world.do("time")) / (KHZ * 1000)

    def sleep(self, seconds):
        self.world.do("run", round(seconds * KHZ * 1000))

    def close(self):
        self.world.sim.stdin.close()
        self.world.sim.wait()


class Pi:
    """same methods as pi.Pi"""

    name = "simulated raspberry pi"
    real = False
    khz = 100

    def __init__(self, world, sda, scl):
        self.world, self.sda, self.scl = world, sda, scl

    def free(self):
        for g in range(2, 28):
            self.world.do("mode", g, "i")

    def mode(self, g, kind):
        self.world.do("mode", g, {"in": "i", "out": "o", "alt": "a"}[kind])

    def put(self, g, v):
        self.world.do("put", g, int(v))

    def get(self):
        return int(self.world.do("get"))

    def spi(self, data, hz, mode=0, ce=0):
        return bytes.fromhex(self.world.do("spi", ce, max(1, round(KHZ * 500 / hz)), mode, bytes(data).hex()))

    def i2c(self, addr, *parts):
        """parts are bytes to write or a number of bytes to read, with a new start before each

        gives bytes of every read, or None if nobody answered
        """
        ops = []
        for p in parts:
            read = isinstance(p, int)
            ops += ["S", f"{addr << 1 | read:02x}"]
            ops += ["r"] * (p - 1) + ["n"] if read else [f"{b:02x}" for b in p]
        got = self.world.do("i2c", self.sda, self.scl, round(KHZ / self.khz / 2), *ops, "P").split()
        out, at = [], 0
        for p in parts:
            read = isinstance(p, int)
            n = p if read else len(p)
            answer = got[at + 1:at + 2 + n]
            at += 2 + n
            if answer[0] == "n" or not read and "n" in answer:
                return None
            if read:
                out.append(bytes(int(b, 16) for b in answer[1:]))
        return out

    def pace(self):
        """time between two steps of a slow program"""
        self.world.do("run", 40)

    def watch(self, talk):
        """every change of its pins while talk() runs, as seconds and a bit for each pin"""
        self.world.do("watch")
        talk()
        got = self.world.do("seen").split()
        return [(int(t) / (KHZ * 1000), int(v)) for t, v in (s.split(":") for s in got)]
