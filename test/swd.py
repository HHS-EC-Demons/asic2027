# SPDX-License-Identifier: Apache-2.0
"""outside swd devices, from arm debug interface v5 serial wire protocol"""

from cocotb.triggers import Timer

from board import now

CLK, DIO = 2, 3
OK, WAIT, FAULT = 1, 2, 4


class LineReset(Exception):
    pass


class Target:
    """debug port with 4 registers and 4 access port registers, wakes in jtag mode"""

    def __init__(self, board, delay_ns=25):
        self.b = board
        self.delay = delay_ns
        self.idcode = 0x0BC11477
        self.ap = {0: 0, 4: 0, 8: 0, 12: 0x24770011}
        self.ctrl = 0
        self.select = 0
        self.rdbuff = 0
        self.sticky = False
        self.busy = 0           # wait answers still to give
        self.flip = 0           # reads still to send with bad parity
        self.swd = False
        self.awake = False
        self.log = []
        self.ones = 0
        self.past = 0           # last 16 bits heard
        self.last = 0
        self.shortest = 1 << 62

    async def rise(self):
        b = self.b
        await b.rise(CLK)
        self.shortest = min(self.shortest, now() - self.last)
        self.last = now()
        v = b.level[DIO]
        self.ones = self.ones + 1 if v else 0
        self.past = self.past >> 1 | v << 15
        return v

    async def heard(self):
        """a bit from a host, which must be steady 4 ns before its clock edge"""
        v = await self.rise()
        self.b.still(DIO, 4)
        return v

    async def bits(self, n):
        v = 0
        for i in range(n):
            v |= await self.heard() << i
            if self.ones >= 50:
                raise LineReset
        return v

    async def send(self, v, n):
        for i in range(n):
            await Timer(self.delay, "ns")
            self.b.drive(DIO, v >> i & 1, "target")
            await self.rise()
        self.ones = 0

    async def let_go(self):
        """one turnaround clock"""
        await Timer(self.delay, "ns")
        self.b.drive(DIO, None, "target")
        await self.rise()

    async def run(self):
        while True:
            try:
                if self.awake:
                    await self.packet()
                else:
                    await self.asleep()
            except LineReset:
                while await self.heard():
                    pass
                self.awake = self.swd
                self.fresh = True

    async def asleep(self):
        while True:
            await self.bits(1)
            if self.past == 0xE79E:
                self.swd = True

    async def packet(self):
        while not await self.bits(1):
            pass
        if not self.awake:
            return
        r = await self.bits(7)
        ap, rd, addr = r & 1, r >> 1 & 1, (r >> 2 & 3) << 2
        if bin(r & 31).count("1") % 2 or r >> 5 != 2:
            self.log.append("bad request")
            self.awake = False
            return
        if self.fresh and (ap, rd, addr) != (0, 1, 0):
            self.log.append("no idcode read after reset")
            self.awake = False
            return
        self.fresh = False
        free = not ap and (addr == 0 or (rd and addr == 4))
        ack = OK
        if not free and self.sticky:
            ack = FAULT
        elif not free and self.busy:
            self.busy -= 1
            ack = WAIT
        self.log.append((ap, rd, addr, ack))
        await self.rise()               # turnaround
        self.ones = 0
        await self.send(ack, 3)
        if ack != OK:
            return await self.let_go()
        if rd:
            v = self.read(ap, addr)
            par = bin(v).count("1") & 1
            if self.flip:
                self.flip -= 1
                par ^= 1
            await self.send(v, 32)
            await self.send(par, 1)
            return await self.let_go()
        await self.let_go()
        v = await self.bits(32)
        if bin(v).count("1") & 1 != await self.bits(1):
            self.sticky = True
            return
        self.write(ap, addr, v)

    def read(self, ap, addr):
        if ap:
            v, self.rdbuff = self.rdbuff, self.ap[addr]
            return v
        if addr == 4:
            return self.ctrl | (self.ctrl & 0x50000000) << 1 | self.sticky << 7
        return {0: self.idcode, 8: self.select, 12: self.rdbuff}[addr]

    def write(self, ap, addr, v):
        if ap:
            self.ap[addr] = v
        elif addr == 0:
            self.sticky = self.sticky and not v & 0x1E
        elif addr == 4:
            self.ctrl = v
        elif addr == 8:
            self.select = v


class Probe:
    """host that drives on falling edges and reads just before rising ones"""

    def __init__(self, board, mhz):
        self.b = board
        self.half = round(500000 / mhz)
        board.drive(CLK, 1, "probe")

    async def clock(self, v=None):
        b = self.b
        b.drive(CLK, 0, "probe")
        b.drive(DIO, v, "probe")
        await Timer(self.half, "ps")
        got = b.level[DIO]
        if v is None:
            b.still(DIO, 4)
        b.drive(CLK, 1, "probe")
        await Timer(self.half, "ps")
        return got

    async def send(self, v, n):
        for i in range(n):
            await self.clock(v >> i & 1)

    async def read(self, n):
        v = 0
        for i in range(n):
            v |= await self.clock() << i
        return v

    async def reset(self, ones=50):
        await self.send((1 << ones) - 1, ones)
        await self.send(0, 2)

    async def switch(self):
        await self.reset()
        await self.send(0xE79E, 16)
        await self.reset()

    async def request(self, ap, rd, addr, spoil=0):
        v = ap | rd << 1 | addr & 12
        v |= (bin(v).count("1") & 1) << 4
        await self.send(0x81 | (v ^ spoil) << 1, 8)
        await self.clock()
        ack = await self.read(3)
        if ack != OK:
            await self.clock()
        return ack

    async def get(self, ap, addr):
        ack = await self.request(ap, 1, addr)
        if ack != OK:
            return ack, None
        v = await self.read(33)
        await self.clock()
        assert bin(v).count("1") % 2 == 0, f"bad parity in {v:x}"
        return ack, v & 0xFFFFFFFF

    async def put(self, ap, addr, v, spoil=0):
        ack = await self.request(ap, 0, addr)
        if ack == OK:
            await self.clock()
            await self.send(v | ((bin(v).count("1") & 1) ^ spoil) << 32, 33)
        return ack
