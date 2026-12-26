# SPDX-License-Identifier: Apache-2.0
"""random programs on rtl and on a reference model"""

import time
import traceback

import cocotb

import fuzz
from compare import Bench, check

TURNS = 6           # input waves per image


async def many(dut, profile, seconds, first=0):
    b = Bench(dut)
    await b.start()
    began, seed, wrong, threads = time.time(), first, [], 0
    total = {"exact": 0, "loose": 0}
    kept = {}
    while time.time() - began < seconds:
        for turn in range(TURNS):
            case = fuzz.case(seed, profile, turn)
            case.prog.data = {k: kept.get(k, 0) for k in range(case.mem[0][1])}
            try:
                rtl, _, bad, count = await check(b, case, load=turn == 0)
                kept = rtl.mem
            except Exception as e:
                rtl, bad, count, kept = None, [repr(e)], {}, {}
                traceback.print_exc()
            threads += len(case.starts)
            for k, v in count.items():
                total[k] += v
            if bad:
                wrong.append((seed, turn))
                print(f"FUZZ {profile} seed {seed} turn {turn} differs {len(bad)} times")
                for x in bad[:6]:
                    print(f"FUZZ    {x}")
                if rtl is None:
                    break
        seed += 1
    print(f"FUZZ {profile} {seed - first} images, {threads} threads, {total}, {len(wrong)} differ")
    assert not wrong, f"{profile} seeds and turns {wrong[:20]}"


@cocotb.test()
@cocotb.parametrize(profile=list(fuzz.PROFILES))
async def programs(dut, profile):
    await many(dut, profile, 25)
