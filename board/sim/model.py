# SPDX-License-Identifier: Apache-2.0
"""serial line and raspberry pi in simulation, for a board which world.cpp makes from a netlist"""

import os
import subprocess

import line

KHZ = int(os.environ.get("KHZ", 30000))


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
    """two spare wires between an acorn and a raspberry pi 5 of another public bench

    a slow edge there may bounce, about one in 800 did on a real board and one in 64 does here
    """
    return [("gpio", 3, first), ("gpio", 4, first + 1), ("spikes", 64)]


def quiet(first):
    """same two wires without a short pulse, since our tape records raw wires and no filter of ours sits before it"""
    return adelaide(first)[:2]


def desk(first):
    """four jumper wires from socket JA to JB of a board with no raspberry pi, its usb cable is made by Usb"""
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

    def lamps(self):
        """number which four lamps of this board show in binary"""
        return int(self.world.do("lamps"))

    def close(self):
        self.world.sim.stdin.close()
        self.world.sim.wait()


class Pi:
    """same methods as pi.Pi"""

    name = "simulated raspberry pi"
    real = False
    khz = 100

    def __init__(self, world, like):
        self.world, self.sda, self.scl, self.swd = world, like.sda, like.scl, like.swd
        self.eyes = dict(like.eyes, half=min(like.eyes["half"], 3000))      # no edge comes late here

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


class Usb:
    """a computer at far end of a usb cable, finds and uses a keyboard as a real one does"""

    def __init__(self, world, plus):
        self.world, self.bit, self.home, self.light, self.want = world, round(KHZ / 1500), 0, 0, 0xC3
        world.do("usb", plus, plus + 1, plus + 2)

    def packet(self, *body):
        self.world.do("run", 3 * self.bit)
        self.world.do("say", self.bit, bytes(body).hex())

    def answer(self):
        got = self.world.do("hear", self.bit)
        return b"" if got == "-" else bytes.fromhex(got)

    def token(self, pid, end):
        v, crc = self.home | end << 7, 31
        for i in range(11):
            crc = crc >> 1 ^ (0x14 if (crc ^ v >> i) & 1 else 0)
        v |= (crc ^ 31) << 11
        self.packet(pid, v & 255, v >> 8)

    def data(self, pid, body):
        """gives handshake of a keyboard"""
        crc = 0xFFFF
        for b in body:
            crc ^= b
            for _ in range(8):
                crc = crc >> 1 ^ (0xA001 if crc & 1 else 0)
        crc ^= 0xFFFF
        self.packet(pid, *body, crc & 255, crc >> 8)
        return self.answer()

    def fetch(self, end):
        """data of one packet from a keyboard, or None if there is none"""
        self.token(0x69, end)
        got = self.answer()
        if len(got) < 3:
            return None
        self.packet(0xD2)
        return got[0], got[1:-2]

    def request(self, *setup, n=0, out=None):
        """a control transfer, gives n bytes or fewer"""
        self.token(0x2D, 0)
        ok, got = self.data(0xC3, setup) == b"\xd2", b""
        if out is not None:
            self.token(0xE1, 0)
            ok &= self.data(0x4B, out) == b"\xd2"
        while ok and n and len(got) < n:
            part = self.fetch(0)
            if part is None:
                return None
            got += part[1]
            if len(part[1]) < 8:
                break
        if n:
            self.token(0xE1, 0)
            ok &= self.data(0x4B, b"") == b"\xd2"
        else:
            ok &= self.fetch(0) == (0x4B, b"")
        return got if ok else None

    def finds(self, vendor, product, seconds):
        self.world.do("line", 2, 400)       # reset
        self.world.do("line", 3, 400)
        first = self.request(0x80, 6, 0, 1, 0, 0, 8, 0, n=8)
        if first is None or self.request(0, 5, 7, 0, 0, 0, 0, 0) is None:
            return False
        self.home = 7
        device = self.request(0x80, 6, 0, 1, 0, 0, 18, 0, n=18)
        config = self.request(0x80, 6, 0, 2, 0, 0, 255, 0, n=255)
        keys = self.request(0x81, 6, 0, 0x22, 0, 0, 63, 0, n=63)
        ready = self.request(0, 9, 1, 0, 0, 0, 0, 0)
        return ready is not None and [len(v or b"") for v in (device, config, keys)] == [18, 34, 63] and \
            device[8:12] == bytes([vendor & 255, vendor >> 8, product & 255, product >> 8])

    def turn(self, seconds):
        """looks for keys 4 times, and moves a light after caps lock"""
        for _ in range(4):
            got = self.fetch(1)
            if got and got[0] == self.want:
                self.want ^= 0x88
                if 0x39 in got[1][2:]:
                    self.light ^= 2
                    self.request(0x21, 9, 0, 2, 0, 0, 1, 0, out=bytes([self.light]))
            self.world.do("run", 4000)
