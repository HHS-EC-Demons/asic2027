#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""repeats faults of our first two runs on a real acorn on a simulated one, each beside its repair

played has one spi sender twice, first with clock and select on both real pads, then with its data there as in this run
slow sends bytes of this run at 2400 baud, where an older nine told wrong words from before a name, and a later one lost 7 after it
bare has i2c_regs listen without its filter to wires with short pulses, as in our second run, then with it

usage visit.py log, then words of bench.py
"""

import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bench  # noqa: E402
import checks  # noqa: E402
import model  # noqa: E402

SENT = [31, 146, 145, 209, 222, 208, 121, 143, 35, 8, 135, 21, 97, 178, 59, 44, 69, 37, 255, 236, 210, 29, 229, 59, 0, 2, 84, 65,
        112, 22, 170, 203, 19, 119, 190, 23, 65, 137, 75, 81, 142, 44, 9, 186, 37, 193, 47, 147, 102, 13, 128, 125, 64, 237, 81, 125]
path, *more = sys.argv[1:]
sys.argv = ["bench.py", "--log", path, "--only", "played,slow,bare", *more]
os.environ.update(LONG="1", PART="0", PARTS="1")
model.Port.long = 0.006         # a sender without a name plays 8 times, so its rests are short
asset, in_order, orders = checks.asset, checks.in_order, []


def twice(name):
    data = asset(name)
    if name == "waves.json":
        data = json.dumps([w for w in json.loads(data) if (w["kind"], w["seed"]) == ("spi", 2)] * 2)
    return data


def then_old(w):
    orders.append([0, 1, 2, 3] if orders else in_order(w))
    return orders[-1]


@checks.check("slow", "42 bytes sent after a name are right at 2400 baud")
def slow(r):
    r.nine = checks.nine_program(r)
    r.fresh()
    talk = checks.nine_live(r, next(i for i in checks.NINE_RATES if checks.usual(r, r.nine.data[i]) == 2400))
    more, texts = r.bytes, [bytes(SENT[i:i + 14]) for i in range(0, len(SENT), 14)]

    def text(n):
        if len(texts) == 3:
            r.port.sleep(0.25)      # a real serial line rests about as long before each text
        return texts.pop(0) if texts else more(n)

    r.bytes = text
    next(talk)
    checks.start_nine(r, r.nine)
    r.b.record()
    want, data, got = next(talk)
    checks.need(checks.nine_said(got) == want and got[2:] == data and len(data) == 42, f"got {got}, sent {data}")
    return "42 of 42 bytes right"


@checks.check("bare", "i2c_regs misses without its filter and never with it")
def bare(r):
    build = r.build
    raw = [("wire in=net1 ck=net0 out=uio3", "wire in=uio3 ck=uio2 out=uio3"),
           ("wire in=net0 ck=net1 out=uio3", "wire in=uio2 ck=uio3 out=uio3")]
    r.build = lambda name, **k: build(name, swap=raw, **k)
    try:
        checks.i2c(r)
    except checks.Fail as e:
        without = str(e)
    else:
        raise checks.Fail("no miss without a filter")
    finally:
        r.build = build
    return f"{checks.i2c(r)}, but {without} without a filter"


checks.asset, checks.in_order = twice, then_old
code = bench.main()
with open(path) as f:
    log = f.read()
played = re.findall(r"\[played\] played spi 2 in order (.*?) said .*? (right|wrong) after (\d+) plays", log)
assert [end for _, end, _ in played] == ["right", "wrong"] and "result failed spi 1 of 2" in log and code == 1, played
assert "[slow] result passed" in log, "bytes sent after a name are wrong"
assert "[bare] result passed" in log, "a filter makes no difference on i2c"
sent, told = re.search(r"\[slow\] nine a name came after \d+ bytes (\w+) words of its recording \[(.*)\]", log).groups()
sent, told = list(bytes.fromhex(sent)), [int(w) for w in told.split(", ") if w]
assert told in [sent[i:i + len(told)] for i in range(len(sent))], (sent, told)
print(f"spi 2 has a name after {played[0][2]} plays with wires in order {played[0][0]} and none after {played[1][2]} in {played[1][0]}")
print(f"at 2400 baud words {told} came from a recording of {sent}, and 42 of 42 bytes sent after a name are right")
