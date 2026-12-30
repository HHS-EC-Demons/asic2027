# SPDX-License-Identifier: Apache-2.0

import cocotb

from chip import fresh
from pulse import collect, start_all, trace_uio, trace_uo, us

FIRST = [500, 1000, 1500, 2000, 2500, 1501, 999, 1750]


@cocotb.test()
@cocotb.parametrize(frame=[3000, 20000])
async def servos(dut, frame):
    """333 Hz for digital servos and 50 Hz for others"""
    c = await fresh(dut)
    await c.write(0, FIRST)
    await c.run("servo", FRAME=frame)
    lines = [trace_uio(c, i) for i in range(8)]
    second = FIRST[::-1]
    await us(100)
    await c.write(0, second)            # counts from next frame on
    await us(frame + 2600)
    for i, line in enumerate(lines):
        highs = line.pulses(1)[-2:]
        assert len(highs) == 2
        start = lines[0].pulses(1)[-2:]
        assert [t for t, _ in highs] == [t for t, _ in start], "rises are not on one clock"
        for (_, w), want in zip(highs, (FIRST[i], second[i])):
            assert abs(w - want) < 0.001 * want, f"servo {i} high for {w} us, wanted {want}"
        assert abs(highs[1][0] - highs[0][0] - frame) < 0.001 * frame
    assert (await c.status())["late"] == 0


@cocotb.test()
async def ppm(dut):
    """sender and receiver at once, receiver hears an outside radio"""
    c = await fresh(dut)
    sent = [1000, 2000, 1500, 1234, 1999, 1001, 700, 2300]
    await c.write(0, sent)
    await start_all(c, "ppm_tx", ("ppm_rx", {}, {"LENGTHS": 32}))
    out = trace_uo(c, 0)

    async def radio(channels, gap):
        for w in channels + [gap]:
            c.set_ui(0, 1)
            await us(300)
            c.set_ui(0, 0)
            await us(w - 300)

    c.set_ui(0, 0)
    await us(4500)
    # around a whole ms, where receiver starts counting afresh
    near = [999.99, 1000.0, 1000.01, 1000.2, 1000.6, 1500, 2000.0, 999.4]
    await radio(near, 4000)
    job = cocotb.start_soon(radio([1100, 1900, 1300, 1700, 1500.4], 4000))
    assert await collect(c, 1, 1) == [8]
    seen = await c.read(32, 8)
    assert all(abs(a - b) <= 1 for a, b in zip(seen, near)), seen
    await job
    c.set_ui(0, 1)
    assert await collect(c, 1, 1) == [5]
    assert await c.read(32, 5) == [1100, 1900, 1300, 1700, 1500]

    highs = out.pulses(1)[1:]               # first one began before our trace
    rises = [t for t, _ in highs]
    assert all(abs(w - 300) < 0.1 for _, w in highs)
    gaps = [b - a for a, b in zip(rises, rises[1:])]
    i = next(i for i, g in enumerate(gaps) if g > 3000)
    before, after = gaps[:i], gaps[i + 1:]
    assert len(before) == 7 and len(after) >= 1
    want = sent[1:] + [20000 - sum(sent)] + sent
    # test clock itself is 40 ppm fast
    assert all(abs(a - b) < 0.05 + b * 1e-4 for a, b in zip(gaps, want)), gaps
    assert (await c.status())["late"] == 0
