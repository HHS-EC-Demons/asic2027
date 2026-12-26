# SPDX-License-Identifier: Apache-2.0

import random

import cocotb

import audio
from board import Board
from chip import CLK_PS, fresh

OUT, IN, POS = 256, 320, 0


async def setup(dut, seed):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    rnd = random.Random(seed)
    out = [rnd.getrandbits(16) for _ in range(64)]
    back = [rnd.getrandbits(16) for _ in range(64)]
    await c.write(OUT, out)
    return c, b, out, back


@cocotb.test()
@cocotb.parametrize(shape=[(32, 1250), (64, 1250), (64, 625), (128, 1250)])
async def audio_controller(dut, shape):
    bits, clocks = shape
    c, b, out, back = await setup(dut, bits + clocks)
    codec = audio.Codec(b, bits, back)
    cocotb.start_soon(codec.run())
    await c.run("audio_ctrl", BITS=bits, CLKS=clocks)
    per = bits // 16
    laps = 64 // per + 3
    await c.cycles(clocks * laps)
    frames = codec.frames()
    assert len(frames) >= laps - 2
    for i, f in enumerate(frames):
        assert len(f) == bits
        assert audio.to_words(f) == [out[(i * per + k) % 64] for k in range(per)]
    got = await c.read(IN, 64)
    assert got == back
    # rate is exact over a few frames after its first, and no half of sck is short
    r, f = codec.rises[bits + 1:], codec.falls[bits + 1:]
    n = bits * 8
    assert abs(r[n] - r[0] - 8 * clocks * CLK_PS) <= 2 * CLK_PS
    period = clocks * CLK_PS / bits
    assert min(y - x for x, y in zip(r, f[1:])) >= 0.35 * period
    assert min(y - x for x, y in zip(f, r)) >= 0.35 * period
    assert (await c.status())["late"] == 0


@cocotb.test()
async def audio_24_bit(dut):
    """host refills one half of a ring while chip plays another"""
    c, b, _, back = await setup(dut, 24)
    codec = audio.Codec(b, 64, back)
    cocotb.start_soon(codec.run())
    rnd = random.Random(24)
    sent = [rnd.getrandbits(24) for _ in range(128)]
    ring = [w for s in sent for w in (s >> 8, (s & 255) << 8)]
    await c.write(OUT, ring[:64])
    await c.run("audio_ctrl")
    for half in range(2, 8):
        while (await c.read(POS))[0] // 32 != (half - 1) % 2:
            pass
        await c.write(OUT + half % 2 * 32, ring[half * 32:half * 32 + 32])
    await c.cycles(1250 * 17)
    got = []
    for f in codec.frames():
        for side in (f[:32], f[32:]):
            assert side[24:] == [0] * 8
            got.append(int("".join(map(str, side[:24])), 2))
    assert len(got) >= 128 and got[:128] == sent


@cocotb.test()
@cocotb.parametrize(shape=[(32, 48), (64, 48.1), (64, 44.1), (64, 96), (128, 48)])
async def audio_target(dut, shape):
    bits, khz = shape
    c, b, out, back = await setup(dut, bits + int(khz))
    ctrl = audio.Clocker(b, bits, back, 1e6 / khz)
    await c.run("audio_tgt", BITS=bits)
    await c.cycles(200)
    per = bits // 16
    # first frame goes to finding ws, and a stop between runs starts both rings over
    for frames in (64 // per + 2, 64 // per + 5):
        await ctrl.run(frames)
        sent = [w for f in ctrl.frames[1:] for w in audio.to_words(f)]
        assert sent == [out[i % 64] for i in range(per * (frames - 2))]
        # chip hears words from second frame on, and last one misses its last bit
        n = per * (frames - 1) - 1
        await c.cycles(400)
        assert await c.read(POS) == [n % 64]
        got = await c.read(IN, 64)
        assert [got[i % 64] for i in range(n - 64, n)] == [back[(per + i) % 64] for i in range(n - 64, n)]
    assert not b.clashes
    assert (await c.status())["late"] == 0
