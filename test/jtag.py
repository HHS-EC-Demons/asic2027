# SPDX-License-Identifier: Apache-2.0
"""outside jtag devices, from ieee 1149.1"""

from cocotb.triggers import Timer

TMS, TDI, TDO, TCK = 0, 1, 2, 3

# state, next with tms low, next with tms high
STATES = {
    "reset": ("idle", "reset"), "idle": ("idle", "seldr"),
    "seldr": ("capdr", "selir"), "capdr": ("shdr", "ex1dr"), "shdr": ("shdr", "ex1dr"),
    "ex1dr": ("padr", "upddr"), "padr": ("padr", "ex2dr"), "ex2dr": ("shdr", "upddr"),
    "upddr": ("idle", "seldr"),
    "selir": ("capir", "reset"), "capir": ("shir", "ex1ir"), "shir": ("shir", "ex1ir"),
    "ex1ir": ("pair", "updir"), "pair": ("pair", "ex2ir"), "ex2ir": ("shir", "updir"),
    "updir": ("idle", "seldr"),
}


class Tap:
    """one device in a chain, any opcode without a register is bypass, as is a reset without an idcode"""

    def __init__(self, board, ir_len, idcode, tdi=TDI, tdo=TDO, id_op=2, data_op=8, data_len=32):
        self.b, self.ir_len, self.idcode = board, ir_len, idcode
        self.tdi, self.tdo = tdi, tdo
        self.id_op, self.data_op, self.data_len = id_op, data_op, data_len
        self.data = 0
        self.state = "reset"
        self.ir = id_op
        self.sh, self.len = 0, 1
        self.seen = set()

    def step(self, tms, tdi):
        s = self.state
        if s == "capdr":
            if self.ir == self.id_op and self.idcode is not None:
                self.sh, self.len = self.idcode, 32
            elif self.ir == self.data_op:
                self.sh, self.len = self.data, self.data_len
            else:
                self.sh, self.len = 0, 1
        elif s == "capir":
            self.sh, self.len = 1, self.ir_len
        elif s in ("shdr", "shir"):
            self.sh = (self.sh | tdi << self.len) >> 1
        self.state = s = STATES[s][tms]
        self.seen.add(s)
        if s == "reset":
            self.ir = self.id_op
        elif s == "updir":
            self.ir = self.sh
        elif s == "upddr" and self.ir == self.data_op:
            self.data = self.sh

    async def run(self):
        b = self.b
        while True:
            await b.rise(TCK)
            b.still(TMS, 10)
            b.still(self.tdi, 10)
            tms, tdi = b.level[TMS], b.level[self.tdi]
            await Timer(10, "ns")
            assert (tms, tdi) == (b.level[TMS], b.level[self.tdi]), "moved within 10 ns after tck"
            self.step(tms, tdi)
            await b.fall(TCK)
            await Timer(15, "ns")
            on = self.state in ("shdr", "shir")
            b.drive(self.tdo, self.sh & 1 if on else None, "tap")


class Controller:
    """drives on falling edges, reads just before rising ones"""

    def __init__(self, board, mhz, tdo=TDO):
        self.b, self.tdo = board, tdo
        self.half = round(500000 / mhz)
        self.watch = None
        for w in (TMS, TDI, TCK):
            board.drive(w, 1, "ctrl")

    async def clock(self, tms, tdi=1):
        b = self.b
        b.drive(TCK, 0, "ctrl")
        b.drive(TMS, tms, "ctrl")
        b.drive(TDI, tdi, "ctrl")
        await Timer(self.half, "ps")
        v = b.level[self.tdo]
        if self.watch:
            self.watch()
        b.drive(TCK, 1, "ctrl")
        await Timer(self.half, "ps")
        return v

    async def moves(self, tms):
        for v in tms:
            await self.clock(v)

    async def shift(self, v, n, out=1):
        """n bits, last one leaves shift when out is 1"""
        got = 0
        for i in range(n):
            got |= await self.clock(out if i == n - 1 else 0, v >> i & 1) << i
        return got

    async def reset(self):
        await self.moves([1, 1, 1, 1, 1, 0])

    async def ir(self, v, n):
        await self.moves([1, 1, 0, 0])
        got = await self.shift(v, n)
        await self.moves([1, 0])
        return got

    async def dr(self, v, n):
        await self.moves([1, 0, 0])
        got = await self.shift(v, n)
        await self.moves([1, 0])
        return got
