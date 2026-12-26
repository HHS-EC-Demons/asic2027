# SPDX-License-Identifier: Apache-2.0
"""outside uart devices, timed in picoseconds and independent of chip clocks"""

from cocotb.triggers import Timer


async def send(setter, data, baud):
    bit = round(1e12 / baud)
    for b in data:
        setter(0)
        await Timer(bit, "ps")
        for i in range(8):
            setter((b >> i) & 1)
            await Timer(bit, "ps")
        setter(1)
        await Timer(bit, "ps")


async def receive(getter, n, baud, limit_ms=50):
    bit = round(1e12 / baud)
    step = bit // 16
    out = []
    waited = 0
    while len(out) < n:
        while getter():
            await Timer(step, "ps")
            waited += step
            assert waited < limit_ms * 1e9, f"uart gave {len(out)} of {n} bytes"
        await Timer(bit + bit // 2 - step // 2, "ps")
        v = 0
        for i in range(8):
            v |= getter() << i
            await Timer(bit, "ps")
        assert getter() == 1, "no stop bit"
        out.append(v)
        waited = 0
    return out
