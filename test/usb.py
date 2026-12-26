# SPDX-License-Identifier: Apache-2.0
"""outside end of a usb 1.1 or 2.0 cable, written from chapters 7, 8 and 9, all timing in ps"""

import cocotb
from cocotb.triggers import Event, First, Timer
from cocotb.utils import get_sim_time

OUT, IN, SOF, SETUP = 0x1, 0x9, 0x5, 0xD
DATA0, DATA1 = 0x3, 0xB
ACK, NAK, STALL = 0x2, 0xA, 0xE


def pid(p):
    return p | (~p & 15) << 4


def crc(bits, poly, n):
    """high bit first long division as chapter 8 draws it, remainder inverted"""
    r = (1 << n) - 1
    for b in bits:
        top = r >> (n - 1) & 1 ^ b
        r = r << 1 & (1 << n) - 1
        if top:
            r ^= poly
    r ^= (1 << n) - 1
    return [r >> i & 1 for i in range(n - 1, -1, -1)]


def to_bits(data):
    return [b >> i & 1 for b in data for i in range(8)]


def to_bytes(bits):
    return [sum(bits[i + k] << k for k in range(8)) for i in range(0, len(bits), 8)]


def token(p, addr, end):
    bits = [addr >> i & 1 for i in range(7)] + [end >> i & 1 for i in range(4)]
    return [pid(p)] + to_bytes(bits + crc(bits, 0x05, 5))


def data(p, payload):
    return [pid(p)] + list(payload) + to_bytes(crc(to_bits(payload), 0x8005, 16))


def now():
    return get_sim_time("ps")


class UsbError(Exception):
    pass


class Cable:
    """d+ and d- between chip and this model, with pull resistors"""

    def __init__(self, chip, low=True, error=0.0, pull=None, dp=0, dm=1):
        self.chip, self.low, self.dp, self.dm = chip, low, dp, dm
        self.bit = round((1e12 / 1.5e6 if low else 1e12 / 12e6) * (1 + error))
        self.ideal = 1e12 / 1.5e6 if low else 1e12 / 12e6
        self.pull = pull if pull else lambda: True      # is a device pull up on
        self.mine = None                                # what this model drives
        self.state = None
        self.moved = Event()
        self.log = []
        self.eop = 0            # when an end of packet last returned to j
        self.clash = 0

    # j and k swap meaning between speeds
    def level(self, name):
        return {"J": (0, 1) if self.low else (1, 0), "K": (1, 0) if self.low else (0, 1),
                "0": (0, 0)}[name]

    def name(self, lv):
        return {self.level("J"): "J", self.level("K"): "K", (0, 0): "0", (1, 1): "1"}[lv]

    def theirs(self):
        oe = int(self.chip.dut.uio_oe.value)
        out = int(self.chip.dut.uio_out.value)
        on = oe >> self.dp & 1, oe >> self.dm & 1
        if on == (0, 0):
            return None
        if on != (1, 1):
            raise UsbError("only one of two wires is driven")
        return out >> self.dp & 1, out >> self.dm & 1

    def settle(self):
        them = self.theirs()
        if them and self.mine and them != self.mine:
            self.clash += 1
        lv = self.mine or them or (self.level("J") if self.pull() else (0, 0))
        if lv != self.state:
            self.state = lv
            self.chip.set_uio(self.dp, lv[0])
            self.chip.set_uio(self.dm, lv[1])
            if self.log and self.log[-1][0] == now():
                self.log.pop()
            self.log.append((now(), self.name(lv)))
            self.moved.set()

    async def run(self):
        d = self.chip.dut
        self.settle()
        while True:
            await First(d.uio_oe.value_change, d.uio_out.value_change, d.uo_out.value_change)
            self.settle()

    def drive(self, name):
        self.mine = None if name is None else self.level(name)
        self.settle()

    async def say(self, body, sync=8, cut=None, stuffing=True):
        """send a packet, sync may lose bits, cut ends it after that many bits"""
        bits = [0] * (sync - 1) + [1] + to_bits(body)
        out, ones = [], 0
        for b in bits[:cut]:
            out.append(b)
            ones = ones + 1 if b else 0
            if ones == 6 and stuffing:
                out.append(0)
                ones = 0
        at = "J"
        for b in out:
            if not b:
                at = "K" if at == "J" else "J"
            self.drive(at)
            await Timer(self.bit, "ps")
        self.drive("0")
        await Timer(2 * self.bit, "ps")
        self.drive("J")
        self.eop = now()
        await Timer(self.bit, "ps")
        self.drive(None)

    async def strobe(self):
        """low speed keep alive"""
        self.drive("0")
        await Timer(2 * self.bit, "ps")
        self.drive("J")
        self.eop = now()
        await Timer(self.bit, "ps")
        self.drive(None)

    async def reset(self, us):
        self.drive("0")
        await Timer(us, "us")
        self.drive(None)
        self.eop = now()

    async def change(self, limit):
        self.moved.clear()
        await First(self.moved.wait(), Timer(max(1, round(limit)), "ps"))
        return self.moved.is_set()

    async def hear(self, limit=18, spread=0.015):
        """a packet from chip, or none if nothing starts within limit bit times"""
        end = now() + limit * self.ideal
        while self.name(self.state) != "K":
            if now() >= end or not await self.change(end - now()):
                return None
        start = last = now()
        self.start = start
        bits, total = [], 0
        while self.name(self.state) != "0":
            if not await self.change(9 * self.ideal):
                raise UsbError("line stopped inside a packet")
            n = round((now() - last) / self.ideal)
            total += n
            drift = now() - start - total * self.ideal
            if abs(drift) > 25e3 + spread * total * self.ideal:
                raise UsbError(f"edge {drift / 1e3} ns off after {total} bits")
            bits += [0] + [1] * (n - 1)
            last = now()
        if not await self.change(4 * self.ideal) or self.name(self.state) != "J":
            raise UsbError("end of packet does not return to j")
        width = now() - last
        lo, hi = (1.25e6, 1.5e6) if self.low else (160e3, 175e3)
        if not lo <= width <= hi:
            raise UsbError(f"end of packet lasts {width / 1e3} ns")
        self.eop = now()
        await Timer(round(1.5 * self.ideal), "ps")
        if self.theirs():
            raise UsbError("wires still driven after a packet")
        return self.decode(bits)

    @staticmethod
    def decode(bits):
        out, ones = [], 0
        for b in bits:
            if ones == 6:
                if b:
                    raise UsbError("no stuffed bit")
                ones = 0
                continue
            out.append(b)
            ones = ones + 1 if b else 0
        if out[:8] != [0] * 7 + [1]:
            raise UsbError(f"bad sync {out[:8]}")
        out = out[8:]
        if len(out) % 8 or not out:
            raise UsbError(f"{len(out)} bits are not whole bytes")
        body = to_bytes(out)
        if body[0] >> 4 != ~body[0] & 15:
            raise UsbError(f"bad pid {body[0]:x}")
        return body


class Host(Cable):
    """a host controller with one device at far end"""

    GAP = 2         # bit times between end of a packet and its next one, least allowed

    async def wait_gap(self):
        await Timer(max(1, self.eop + round(self.GAP * self.bit) - now()), "ps")

    async def answer(self):
        """what a device replies, checked for turnaround"""
        eop = self.eop
        got = await self.hear()
        if got:
            gap = (self.start - eop) / self.ideal
            if not 2 <= gap <= 6.5:
                raise UsbError(f"answer came after {gap} bit times")
        return got

    async def send(self, p, addr, end, payload, which, spoil=0):
        """setup or out transaction, returns handshake pid or none"""
        await self.wait_gap()
        await self.say(token(p, addr, end))
        await self.wait_gap()
        body = data(which, payload)
        body[-1] ^= spoil
        await self.say(body)
        got = await self.answer()
        return got[0] & 15 if got else None

    async def fetch(self, addr, end, ack=True):
        """in transaction, returns pid and payload"""
        await self.wait_gap()
        await self.say(token(IN, addr, end))
        got = await self.answer()
        if not got:
            return None, None
        p = got[0] & 15
        if p not in (DATA0, DATA1):
            return p, None
        if got != data(p, got[1:-2]):
            raise UsbError("bad crc from device")
        if ack:
            await self.wait_gap()
            await self.say([pid(ACK)])
        return p, got[1:-2]

    async def control(self, addr, kind, request, value=0, index=0, length=0, out=None):
        """whole control transfer, returns bytes read, or stall"""
        n = len(out) if out else length
        s = [kind, request, value & 255, value >> 8, index & 255, index >> 8, n & 255, n >> 8]
        assert await self.send(SETUP, addr, 0, s, DATA0) == ACK
        want = DATA1
        if out:
            for i in range(0, len(out), 8):
                r = await self.send(OUT, addr, 0, out[i:i + 8], want)
                if r == STALL:
                    return "stall"
                assert r == ACK
                want ^= DATA0 ^ DATA1
        elif length:
            got = []
            while True:
                p, part = await self.fetch(addr, 0)
                if p == STALL:
                    return "stall"
                assert p == want, f"pid {p}, wanted {want}"
                got += part
                want ^= DATA0 ^ DATA1
                if len(part) < 8 or len(got) >= length:
                    break
            assert await self.send(OUT, addr, 0, [], DATA1) == ACK
            return got
        p, part = await self.fetch(addr, 0)
        if p == STALL:
            return "stall"
        assert (p, part) == (DATA1, [])
        return []
