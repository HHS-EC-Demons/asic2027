# SPDX-License-Identifier: Apache-2.0
"""random host frames, cut at any bit, at any legal speed, while threads use memory on nearly every clock"""

import random

import cocotb

from chip import asm, fresh
from model import Queue

FRAMES = 400
WORDS = [*range(128), *range(480, 512)]     # none of a queue or of a thread
HOGS = """
        mov z, 0x1111
        mov p, 0x2222
        mov q, 0x3333
""" + "loop:   ld x, [0]\n" + "        st x, [my+1]\n        ld y, [z+3]\n" * 30 + "        jmp loop\n"
ADDRESSED = {1, 2, 3, 9, 10}
WRITE, READ, PUSH, PULL, START, STOP, STATUS, REGISTER = range(2, 10)


class Host:
    """what our chip should hold and answer"""

    def __init__(self):
        self.mem = [0] * 512
        self.queues = [Queue(self.mem, 128 + 16 * q) for q in range(8)]
        self.alive = 0

    def status(self, at):
        lens = [len(q) for q in self.queues]
        queues = sum((n < 16) << 8 + q | (n > 0) << q for q, n in enumerate(lens))
        return [self.alive, self.alive, 0, queues, 0, 0x2027, 0x400, 0x2027][at % 8]

    def answer(self, cmd, arg, at):
        """a word taken as its first bit moves, with none from an empty queue"""
        if cmd == PULL:
            return self.queues[arg & 7].pull() if len(self.queues[arg & 7]) else None
        return {READ: lambda: self.mem[at], STATUS: lambda: self.status(at),
                REGISTER: lambda: [0x1111, 0x2222, 0x3333][at - 2]}[cmd]()

    def take(self, cmd, arg, at, word):
        if cmd == WRITE:
            self.mem[at] = word
        elif cmd == PUSH and len(self.queues[arg & 7]) < 16:
            self.queues[arg & 7].push(word)
        elif cmd == START:
            self.alive |= self.alive + 1        # lowest free slot
        elif cmd == STOP:
            self.alive &= ~word


def frame(r, host):
    """command, argument, address and words of one frame"""
    slots = [t for t in range(asm.SLOTS) if host.alive >> t & 1]
    cmd = r.choice([WRITE, READ, PUSH, PULL] * 4 + [STATUS] * 2 + [START] * 3 + [STOP, REGISTER, 0, 1, 10, 15])
    n = r.randint(1, 6)
    if cmd == START and len(slots) + n > asm.SLOTS or cmd == REGISTER and not slots:
        cmd = STATUS
    if cmd == STATUS:
        n = r.randint(1, 9)
    arg, at = r.randrange(16), 0
    if cmd in (WRITE, READ):
        at = r.choice([a for a in WORDS if a + n - 1 in WORDS])
    elif cmd == REGISTER:
        arg, at = r.choice(slots), r.randint(2, 4)
        n = r.randint(1, 5 - at)
    elif cmd in ADDRESSED:
        at = r.randrange(200, 1000)     # program words nobody runs, or polynomials
    words = [r.choice((r.getrandbits(16), 0, 0xFFFF, 1 << r.randrange(16))) for _ in range(n)]
    if cmd == START:
        words = [0] * n
    elif cmd == STOP:
        words = [w & r.getrandbits(16) for w in words]
    return cmd, arg, at, words


@cocotb.test()
async def any_frame(dut):
    r, host, c = random.Random(27), Host(), await fresh(dut)
    await c.load(asm.assemble(HOGS))
    for at in 0, 480:
        first = [r.getrandbits(16) for a in WORDS if a - at in range(256)]
        await c.write(at, first)
        host.mem[at:at + len(first)] = first
    seen = set()
    for i in range(FRAMES):
        cmd, arg, at, words = frame(r, host)
        reads = cmd in (READ, PULL, STATUS, REGISTER)
        send, size = cmd << 4 | arg, 8
        if cmd in ADDRESSED:
            send, size = send << 16 | at, 24
        head = size
        for w in words:
            send, size = (send << 24, size + 24) if reads else (send << 16 | w, size + 16)
        n = size if r.random() < .7 else r.randint(0, size)        # bits before a frame ends
        c.half = r.randint(2, 7)
        c.set_ui(5, 0)
        await c.cycles(4)
        got = await c.bits(send >> size - n, n)
        await c.cycles(4)
        c.set_ui(5, 1)
        await c.cycles(r.randint(4, 12))
        want = 0
        for k, w in enumerate(words):
            moved = n - head - k * (24 if reads else 16)
            if reads and moved > 0:
                a = host.answer(cmd, arg, at + k)
                want |= (0 if a is None else 1 << 16 | a) << size - head - 24 * (k + 1)
            elif not reads and moved >= 16:
                host.take(cmd, arg, at + k, w)
        assert got == want >> size - n, f"frame {i} {cmd:x}{arg:x} at {at}, {n} of {size} bits, {got:x} {want >> size - n:x}"
        seen.add((cmd, n == size, len([t for t in range(14) if host.alive >> t & 1]) > 9))
    c.half = 4
    for at, size in (0, 128), (480, 32):
        assert await c.read(at, size) == host.mem[at:at + size]
    assert len(seen) > 30, "too few kinds of frames met busy threads"
