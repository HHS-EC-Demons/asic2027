# SPDX-License-Identifier: Apache-2.0
"""four infrared remotes of our chip against linux itself

WAY=send make COCOTB_TEST_MODULES=linux_remotes     # our senders play random codes, their times go to remotes.json
sudo python3 ../board/loopback.py remotes.json      # linux names these and adds times for random codes of its own
WAY=hear make COCOTB_TEST_MODULES=linux_remotes     # our receivers name these
"""

import json
import os
import random
import sys

import cocotb

import ir
from chip import ROOT, fresh
from pulse import start_all, trace_uo, us
from test_remotes import APART, FAST, KHZ, carrier, one_of, own, pad

sys.path.insert(0, os.path.join(ROOT, "board"))
from checks import remote  # noqa: E402

FILE, WAY, CODES = os.path.join(ROOT, "test", "remotes.json"), os.environ.get("WAY"), 10


@cocotb.test(skip=WAY != "send")
async def send(dut):
    """on and off times of our four senders"""
    rnd, out = random.Random(11), []
    c = await fresh(dut)
    await start_all(c, *[(f"{k}_tx", {"net0": f"net{i}", 0: i}, own(f"{k}_tx")) for i, k in enumerate(KHZ)])
    lamp = trace_uo(c, 0)
    await us(1000)
    for n in range(CODES):
        for i, kind in enumerate(KHZ):
            words, proto, code = remote(rnd, kind, n & 1)
            del lamp.edges[:-1]
            await c.push(i, words)
            await us((APART[kind] + 9000) / FAST)
            times = [round(FAST * t) for t in ir.spans(ir.bursts(lamp, FAST * KHZ[kind]))]
            out.append(dict(kind=kind, words=words, proto=proto, code=code, toggle=n & 1 if kind in ("rc5", "rc6") else 0, times=times))
    with open(FILE, "w") as f:
        json.dump(dict(sent=out), f)
    dut._log.info(f"SENT {len(out)} codes")


@cocotb.test(skip=WAY != "hear")
async def hear(dut):
    """our receiver part and four receivers at once name each code of linux, and no other one says anything"""
    with open(FILE) as f:
        codes = json.load(f)["heard"]
    c = await fresh(dut)
    c.set_ui(0, 0)
    cocotb.start_soon(pad(c, 0))
    await start_all(c, ("ir_part", {}, own("ir_part")),
                    *[(f"{k}_rx", {"ui0": "uio0", 1: 4 + i}, own(f"{k}_rx")) for i, k in enumerate(KHZ)])
    await us(1000)
    for one in codes:
        await carrier(c, one["times"], KHZ[one["kind"]], 1)
        await us(9000 / FAST)
        await one_of(c, one["kind"], one["words"])
    assert len(codes) == CODES * len(KHZ) and (await c.status())["late"] == 0
    dut._log.info(f"HEARD {len(codes)} codes")
