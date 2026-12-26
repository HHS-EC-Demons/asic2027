# SPDX-License-Identifier: Apache-2.0

import cocotb

import spdif
from chip import fresh, program

HEARD, ERRS = 48, 83
STATUS = [0x04, 0, 0, 0x02, 0x02] + [0] * 19


def tone(n):
    return [((i * 7919 + 1) & 0xFFFF, (0xFFFF - i * 104729) & 0xFFFF) for i in range(n)]


async def begin(dut, entry):
    c = await fresh(dut)
    prog = program("spdif")
    await c.load(prog)
    return c, prog.labels[entry]


def check(got, pairs):
    """a few silent frames may come first, then samples on their right sides, then silence"""
    lead = next(i for i, g in enumerate(got) if g[2])
    assert lead % 2 == 0 and lead <= 4
    for i, (name, sample, valid, user, status) in enumerate(got):
        n, right = divmod(i, 2)
        assert name == ("W" if right else "M" if n % 192 else "B")
        assert user == 0 and status == STATUS[n % 192 // 8] >> (n % 8) & 1
        k = n - lead // 2
        if 0 <= k < len(pairs):
            assert valid and sample == pairs[k][right] << 8
        else:
            assert not valid and sample == 0


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def sends(dut):
    c, pc = await begin(dut, "send")
    pairs = tone(200)
    flat = [v for p in pairs for v in p]
    await c.push(0, flat[:8])
    log = cocotb.start_soon(spdif.record(c, 2 * 199 * 48))
    await c.go(pc)
    at = 8
    while at < len(flat):
        if not (await c.status())["queues"] & 1:
            await c.push(0, flat[at:at + 8])
            at += 8
    edges = await log
    ui, jitter, _ = spdif.measure(edges)
    assert abs(ui * 128 * 48000 / 1e12 - 1) < 1e-4
    # iec 60958-3 asks for 0.05 of a cell, and edges on a 60 mhz clock can not do better
    assert jitter < 0.051 * ui, f"jitter {jitter / 1e3} ns"
    got = spdif.parse(edges)
    assert len(got) > 2 * 192
    check(got, pairs)
    assert (await c.status())["late"] == 0


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def fills_gaps_with_silence(dut):
    c, pc = await begin(dut, "send")
    await c.push(0, [1, 2, 3, 4])
    log = cocotb.start_soon(spdif.record(c, 800))
    await c.go(pc)
    got = spdif.parse(await log)
    assert len(got) > 10
    check(got, [(1, 2), (3, 4)])


@cocotb.test(timeout_time=20, timeout_unit="ms")
@cocotb.parametrize((("rate", "jitter", "flip"), [(48000, 0, 0), (48000, 25000, 1), (47900, 25000, 0),
                                               (48100, 25000, 1)]))
async def hears(dut, rate, jitter, flip):
    c, pc = await begin(dut, "hear")
    c.set_ui(0, flip)
    await c.go(pc)
    whole = rate == 48000
    n = 240 if whole else 40
    status = [0x25, 0x10, 0xC3, 0x02, 0x0B] + list(range(19))
    pairs = tone(n)
    wire = lambda v: c.set_ui(0, v)
    sender = cocotb.start_soon(spdif.play(wire, spdif.cells(pairs, status, 180), rate, jitter, flip))
    got = await c.drain(1, 2 * (n - 5), 2 * n * 6)
    await sender
    flat = [v for p in pairs for v in p]
    # a few frames pass before its first preamble is found
    at = next(i for i in range(0, 12, 2) if flat[i:i + 6] == got[:6])
    wrong = [(i, a, b) for i, (a, b) in enumerate(zip(got, flat[at:])) if a != b]
    assert not wrong, (len(wrong), wrong[:4])
    if whole:
        words = [a | b << 8 for a, b in zip(status[::2], status[1::2])]
        assert await c.read(HEARD, 12) == words
    assert await c.read(ERRS) == [0]


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def hears_again_after_noise(dut):
    c, pc = await begin(dut, "hear")
    await c.go(pc)
    line = lambda v: c.set_ui(0, v)
    pairs = tone(30)
    flat = [v for p in pairs for v in p]
    good = spdif.cells(pairs, STATUS)
    await spdif.play(line, good[:700] + [1, 0, 0, 1, 0, 1, 1] + [0] * 30 + [1] * 50)
    while (await c.pull(1))[0] is not None:
        pass
    # turning over a parity bit turns over all that follows
    k = 128 * 10 + 63
    sender = cocotb.start_soon(spdif.play(line, good[:k] + [v ^ 1 for v in good[k:]]))
    got = []
    idle = 0
    while not sender.done() or idle < 5:
        new = [v for v in await c.pull(1, 4) if v is not None]
        idle = 0 if new else idle + 1
        got += new
    assert got[-40:] == flat[-40:]
    assert await c.read(ERRS) == [1]
