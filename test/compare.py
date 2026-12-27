# SPDX-License-Identifier: Apache-2.0
"""runs one program on rtl and on a reference model, and lists differences"""

import copy
import re
import time
from collections import Counter

import cocotb
from cocotb.triggers import First, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time

from chip import CLK_PS, Chip
from model import NEVER, POLYS, Heard, Mixed, Model, Timing

WIRE = {f"uio{i}": i for i in range(8)} | {f"ui{i}": 8 + i for i in range(5)}
OUT = {i: f"uio{i}" for i in range(8)} | {8 + i: f"uo{i}" for i in range(6)}
# clocks per instruction, 14 busy threads get one each 14 clocks
PACES = [Timing(3, 3), Timing(18, 18), Timing(3, 18, 1), Timing(3, 8, 2), Timing(6, 12, 3)]
MORE = [Mixed(3, 18, i) for i in range(40)]
LATER = 20000           # clocks after which a result has to be the same still
ASKS = ("start", "stop", "push", "pull", "dmem_rd", "dmem_wr", "imem", "reg", "poly")      # by a host
READS = "pull", "dmem_rd", "reg", "tape"
STEPS = ("pc", "run", "ph", "first", "rem", "hs", "late", "rf", "ck", "in", "rc", "dv", "doe", "pins", "mode", "p", "q")
REGS = {"x": 0, "y": 1, "z": 2, "p": 3, "q": 4, "h": 7, "pins": 8, "mode": 9, "guard": 10}      # a host reads five


class Host(Chip):
    """same host with one timer per wait, it acts between clock edges"""

    async def cycles(self, n):
        await Timer(n * CLK_PS, "ps")


class Bench:
    """a chip whose uio wires are open to an outside world, any low wins"""

    def __init__(self, dut):
        self.dut = dut
        self.c = Host(dut)
        self.trace, self.tape, self.off = {}, {}, 0
        self.zero = 0
        self.outside = 0xFF     # uio levels from outside

        core, ram = dut.user_project.u_core, "i_SRAM_1P_behavioral_bm_bist"
        self.host = dut.user_project.u_host
        self.code = getattr(core.u_imem.ram, ram).memory
        self.data = getattr(core.u_dmem.ram, ram).memory
        self.core, self.issued, self.asked, self.answers = core, {}, [], {}
        self.near = Counter()   # stops of threads, of copies on their way, and beside a failed claim

    def load(self, prog, code=True):
        """writes straight to memory, a host needs 256 clocks per instruction"""
        for i, w in enumerate(prog.code if code else []):
            self.code[i].value = w
        for i, v in prog.data.items():
            self.data[i].value = v

    def state(self):
        """what a host would read, on this very clock"""
        x = self.core
        status = {k: int(getattr(x, "s_" + k).value) for k in ("alive", "solo", "late")} | {"irq": int(x.irq.value)}
        fill = int(x.fill.value)        # copies on their way
        status["alive"] |= fill
        status["solo"] |= fill & int(x.solo.value)
        ends = [(int(x.rp[q].value), int(x.wp[q].value)) for q in range(8)]
        return status, {q: [int(self.data[128 + 16 * q + i % 16].value) for i in range(r, r + (w - r) % 32)]
                        for q, (r, w) in enumerate(ends) if r != w}

    def registers(self, slot):
        return [int(getattr(self.core.slot[slot].t, name).value) for name in REGS]

    def clock(self):
        """rising edges since reset ended"""
        return int((get_sim_time("ps") - self.zero) / CLK_PS + 0.5)

    async def start(self):
        await self.c.start()
        await RisingEdge(self.dut.clk)
        await Timer(CLK_PS // 2, "ps")
        cocotb.start_soon(self.watch())
        for signal in self.core.x_live, self.core.x_tid, self.core.h_stop:     # a stop may hold up a fork
            cocotb.start_soon(self.hear(signal))
        for signal in self.core.h_ack, self.core.h_took, self.core.h_irq_clr:
            cocotb.start_soon(self.serve(signal))
        cocotb.start_soon(self.answer())
        for signal in self.core.t_live, self.core.tl:
            cocotb.start_soon(self.hear_tape(signal))

    async def hear(self, signal):
        """notes when each thread runs an instruction, or has to wait"""
        while True:
            await signal.value_change
            await ReadOnly()
            x = self.core
            self.issued.pop(self.clock(), None)
            if str(x.x_live.value) == "1":
                self.issued[self.clock()] = int(x.x_tid.value), str(x.x_wait.value) == "1", int(x.x_pc.value)

    async def serve(self, signal):
        """notes what a host asks for, on a clock when our chip serves it"""
        x, h = self.core, self.host
        while True:
            await signal.value_change
            await ReadOnly()
            if str(signal.value) != "1":
                continue
            if signal is x.h_ack:
                done = {"reg": x.h_rgo} | dict.fromkeys(("push", "pull", "dmem_rd", "dmem_wr"), x.h_mem)
                kinds = [k for k in ASKS[1:]
                         if str(getattr(h, "h_" + k).value) == "1" and str(done.get(k, x.h_ack).value) == "1"]
                if str(x.t_ack.value) == "1":
                    kinds.append("tape")
            else:
                kinds = ["start" if signal is x.h_took else "irq_clr"]
            if "stop" in kinds:
                for name in "alive", "fill", "refute":
                    self.near[f"stop {name}"] += int(getattr(x, name).value) & int(h.h_wdata.value) > 0
            for k in kinds:
                self.asked.append((self.clock(), k, *(int(r.value) for r in (h.h_id, h.h_addr, h.h_wdata))))

    async def answer(self):
        x = self.core
        while True:
            await x.h_done.value_change
            await ReadOnly()
            if str(x.h_done.value) == "1":
                k, kind = next((x[:2] for x in reversed(self.asked) if x[1] in READS), (None, None))
                if kind != "tape":          # its words may be unwritten
                    self.answers[k] = int(x.h_rdata.value) if str(x.h_valid.value) == "1" else "nothing"

    def ask(self, kind, who, addr, word):
        """leaves a request where our host port would, right between two clock edges"""
        h = self.host
        waits = [k for k in ASKS if str(getattr(h, "h_" + k).value) == "1"]
        if waits not in ([], ["start"]) or self.clock() - self.asked[-1][0] < 8:
            return                      # an older one goes first, with its answer
        h.h_id.value, h.h_addr.value = who, addr
        if kind not in (*READS, "irq_clr"):         # any other command drops a start that waits
            h.h_start.value, h.h_wdata.value = 0, word
        getattr(h, "h_" + kind).value = 1

    async def hear_tape(self, signal):
        """notes how far tape time is from real time, its levels, and whether it plays"""
        x, half = self.core, 1 << 15
        while True:
            await signal.value_change
            while True:
                await ReadOnly()
                if not x.tn.value.is_resolvable or not x.tl.value.is_resolvable:
                    break
                off, plays = int(x.tn.value) - int(x.now.value), not int(x.t_live.value)
                self.off += (off - self.off + half) % (2 * half) - half     # both wrap at 16 bits
                self.tape[self.clock()] = self.off, int(x.tl.value), plays
                if not plays or signal is x.tl:
                    break
                await RisingEdge(self.dut.clk)

    async def reset(self, ui, uio):
        self.c.ui, self.outside = 0x20 | ui, uio
        self.dut.rst_n.value = 0
        self.level()
        self.dut.ui_in.value = self.c.ui
        await self.c.cycles(6)
        self.dut.rst_n.value = 1
        self.level()                    # chip drives nothing any more
        self.zero = get_sim_time("ps")
        self.pads = self.now()
        self.trace, self.issued, self.tape, self.off, self.asked, self.answers = {}, {}, {}, 0, [], {}
        await self.c.cycles(6)

    def level(self):
        out, oe = int(self.dut.uio_out.value), int(self.dut.uio_oe.value)
        self.c.uio = self.outside & (out | ~oe) & 255
        self.dut.uio_in.value = self.c.uio

    def now(self):
        d = self.dut
        uo, out, oe = int(d.uo_out.value), int(d.uio_out.value), int(d.uio_oe.value)
        return {i: (out >> i & 1 if oe >> i & 1 else None) for i in range(8)} | {
            8 + i: uo >> i & 1 for i in range(6)}

    async def watch(self):
        d = self.dut
        while True:
            await First(d.uo_out.value_change, d.uio_out.value_change, d.uio_oe.value_change)
            if not d.rst_n.value or not d.uio_oe.value.is_resolvable:
                continue
            new = self.now()
            for w, v in new.items():
                if v != self.pads[w]:
                    self.trace.setdefault(w, []).append((self.clock(), v))
            self.pads = new
            self.level()

    async def play(self, waves, asks=()):
        """waves hold clock, wire, level, and asks hold clock and a request"""
        for k, w, v in sorted([*waves, *((k, 99, x) for k, *x in asks)]):
            if k > self.clock():
                await self.c.cycles(k - self.clock())
            if w == 99:
                self.ask(*v)
            elif w < 8:
                self.outside = self.outside & ~(1 << w) | v << w
                self.level()
            else:
                self.c.set_ui(w - 8, v)


class Case:
    """one program, its input levels over time, and where to look afterwards"""

    def __init__(self, prog, waves, starts=(0,), ui=0, uio=0xFF, end=2000, mem=(), regs=(),
                 polys=POLYS, peek=False, asks=()):
        self.prog, self.waves, self.starts, self.asks = prog, sorted(waves), starts, asks
        self.ui, self.uio, self.end = ui, uio, end      # end counts clocks after first wave
        self.mem, self.regs, self.polys = mem, regs, polys
        self.peek = peek        # look inside instead of asking as a host, threads may still run


class Seen:
    """what a host and a logic analyzer can see"""


def tidy(trace):
    """one level per wire and clock, without steps between simulator deltas"""
    out = {}
    for w, rows in trace.items():
        old = None if w < 8 else 1      # output only pins idle high
        for k, v in sorted(dict(rows).items()):
            if v != old:
                out.setdefault(w, []).append((k, int(v) if v is not None else v))
            old = v
    return out


async def on_rtl(b, case, load=True):
    c, began = b.c, time.time()
    await b.reset(case.ui, case.uio)
    b.load(case.prog, load)
    if case.polys != POLYS:
        await c.frame(10, addr=0, words=[p >> s & 0xFFFF for p in case.polys for s in (0, 16)])
    s = Seen()
    await c.frame(6, words=list(case.starts))
    ready = time.time()
    await c.cycles(80 + 24 * len(case.starts))    # time for slow threads to get ready
    s.zero = b.clock()
    await b.play([(s.zero + k, w, v) for k, w, v in case.waves], [(s.zero + k, *x) for k, *x in case.asks])
    await c.cycles(s.zero + case.end - b.clock())
    ran = time.time()
    s.trace = tidy(b.trace)
    # an instruction on this very clock has done nothing yet
    s.issued = [(slot, k, wait, pc) for k, (slot, wait, pc) in b.issued.items() if k < b.clock()]
    s.tape = [(k, v) for k, v in b.tape.items() if k < b.clock()]
    s.asked = [x for x in b.asked if x[0] < b.clock()]
    s.answers = {k: v for k, v in b.answers.items() if k < b.clock() - 5}
    s.mem = {a: int(b.data[a].value) for first, n in case.mem for a in range(first, first + n)}
    if case.peek:
        s.status, s.queues = b.state()
        busy = {slot for slot, k, _, _ in s.issued if k > b.clock() - 5}
        there = int(b.core.alive.value)
        s.regs = {t: b.registers(t) for t in range(16) if there >> t & 1 and t not in busy}
    else:
        s.status = await c.status()
        s.regs = {t: await c.reg(t, 0, 5) for t in case.regs}
    end, stays = b.clock(), 0xFFFF
    for _ in range(100):
        await c.cycles(1)
        stays &= int(b.core.alive.value)
    s.awake = {t for t in range(16) if not stays >> t & 1} | {t for k, (t, _, _) in b.issued.items() if k >= end}
    if not case.peek:
        s.queues = {q: [v for v in await c.pull(q, 16) if v is not None]
                    for q in range(8) if s.status["queues"] >> q & 1}
    s.took = {"load": ready - began, "run": ran - ready, "read": time.time() - ran}
    return s


async def steps(b, case):
    """state of each thread on rtl, a row for each clock when something other than time changed, and how tape moved"""
    rows, last = [], {}

    async def look():
        while True:
            await RisingEdge(b.dut.clk)
            await ReadOnly()
            alive = b.core.alive.value
            if not alive.is_resolvable:
                continue
            for t in (t for t in range(16) if int(alive) >> t & 1 or t in last):
                x = b.core.slot[t].t
                now = [str(x.alive.value), *(getattr(x, name).value for name in STEPS)]
                now = [f"{int(v):x}" if hasattr(v, "is_resolvable") and v.is_resolvable else str(v) for v in now]
                if last.get(t) != now:
                    old, last[t] = last.get(t, [None] * len(now)), now
                    ago = int(x.ago.value)
                    rows.append((b.clock(), t, ago - (ago >> 16 << 17), " ".join(
                        f"{name} {v}" for name, v, o in zip(("alive", *STEPS), now, old) if v != o)))
    task = cocotb.start_soon(look())
    rtl = await on_rtl(b, case)
    task.cancel()
    return [(k - rtl.zero, *x) for k, *x in rows], [(k - rtl.zero, *x) for k, x in rtl.tape]


def on_model(case, rtl, timing, kind=Model):
    zero = rtl.zero
    m = kind(case.prog.code, case.prog.data, case.polys, copy.deepcopy(timing))
    host = 0x20 | (case.starts[-1] & 1) << 6        # cs is high, mosi keeps its last bit
    m.outside = m.lv = m.was = case.uio | (host | case.ui) << 8 | 0xFFFF0000
    m.outside &= 0xFFFF
    if timing.exact:
        m.lv = m.was = m.lv & ~(15 << 20)       # tape starts low
    if timing.exact:
        for k, v in rtl.tape:
            m.later(k, "tape", None, v)
        for k, *v in rtl.asked:
            m.later(k, "host", None, v)
    else:
        for k, kind, _, _, pc in rtl.asked:
            if kind == "start":
                m.run(k)
                m.start(pc & 511).t = k + 1
    m.wave((zero + k, w, v) for k, w, v in case.waves)
    m.run(zero + case.end - (timing.exact and case.peek))   # events of a last clock show on a next one
    if timing.exact:
        m.settle()
    s = results(m, case, rtl)
    s.trace = tidy(m.trace)
    if timing.exact:
        s.stuck = [t for t, th in m.threads.items()
                   if th.ready == NEVER and t not in rtl.awake and not m.waits(th, m.code[th.pc & 511])]
        s.path, s.odd, s.clash, s.answers = m.timing, m.odd[:3], m.clash, m.answers
        return s
    # a host reads slowly, so results that still change have no value
    m.run(zero + case.end + LATER)
    end = results(m, case, rtl)
    for name in ("mem", "regs", "queues"):
        old, new = getattr(s, name), getattr(end, name)
        setattr(s, name, {k: v if new.get(k) == v else object() for k, v in old.items()} | {
            k: object() for k in new if k not in old})
    for name, old in s.status.items():
        s.status[name] = [v if v == new else object() for v, new in zip(old, end.status[name])]
    return s


def results(m, case, rtl):
    ids = {**m.done, **m.threads}
    s = Seen()
    s.status = {"irq": [m.irq], "alive": [int(t in m.threads) for t in range(16)],
                "solo": [int(t in m.threads and m.threads[t].alone) for t in range(16)],
                "late": [ids[t].late if t in ids else None for t in range(16)]}
    s.mem = {a: m.mem[a] for first, n in case.mem for a in range(first, first + n)}
    s.regs = {t: [ids[t].r[i] for i in REGS.values()] if t in ids else None for t in rtl.regs}
    s.queues = {q: list(v) for q, v in enumerate(m.queues) if v}
    return s


def same(rows):
    return all(r == rows[0] for r in rows)


def differences(rtl, models):
    """checks whatever every timing of a model agrees on, returns differences and a count"""
    bad, count = [], {"exact": 0, "loose": 0}

    def look(name, got, want):
        if same(want) and want[0] is not None:
            count["exact"] += 1
            if got != want[0]:
                bad.append(f"{name} rtl {got} model {want[0]}")
        else:
            count["loose"] += 1

    for w in OUT:
        rows = [m.trace.get(w, []) for m in models]
        got = rtl.trace.get(w, [])
        for i, at in enumerate(zip(*rows)):
            if not same([v for _, v in at]):
                break
            t = [k for k, _ in at]
            k, v = got[i] if i < len(got) else (None, "no change")
            name = f"{OUT[w]} change {i} at {t[0] - rtl.zero}"
            look(name, v, [v for _, v in at])
            if k is not None:
                look(name + " time", k - rtl.zero, [x - rtl.zero for x in t])
        if same([[v for _, v in r] for r in rows]) and len(got) > len(rows[0]):
            bad.append(f"{OUT[w]} extra change on rtl {[(k - rtl.zero, v) for k, v in got[len(rows[0]):]]}")
    for name, n in ("irq", 1), ("alive", 16), ("solo", 16), ("late", 16):
        for t in range(n):
            look(f"{name} {t}", rtl.status[name] >> t & 1, [m.status[name][t] for m in models])
    for a in rtl.mem:
        look(f"mem {a}", rtl.mem[a], [m.mem[a] for m in models])
    for t, r in rtl.regs.items():
        for i, (name, v) in enumerate(zip(REGS, r)):
            look(f"thread {t} {name}", v, [m.regs[t][i] if isinstance(m.regs[t], list) else None for m in models])
    for q in set(rtl.queues).union(*(m.queues for m in models)):
        rows = [m.queues.get(q, []) for m in models]
        got = rtl.queues.get(q, [])
        if not all(isinstance(r, list) for r in rows):
            continue
        for i, at in enumerate(zip(*rows)):
            if not same(at):
                break
            look(f"queue {q} word {i}", got[i] if i < len(got) else "missing", at)
        if same(rows) and len(got) > len(rows[0]):
            bad.append(f"queue {q} extra words on rtl {got[len(rows[0]):]}")
    return bad, count


async def check(b, case, load=True, cover=Model, settle=True):
    """a replay with timing of rtl settles what depends on it, see rtl.off"""
    rtl = await on_rtl(b, case, load)
    models, bad, count = judge(rtl, case)
    m, rtl.off, all_exact = replay(rtl, case, cover)
    count["replayed"] = all_exact["exact"]
    if settle and not rtl.off:
        bad = []
    return rtl, [*models, m], bad, count


def judge(rtl, case, kind=Model, more=MORE):
    """a difference counts once many more paces agree against rtl"""
    models = [on_model(case, rtl, pace, kind) for pace in PACES]
    bad, count = differences(rtl, models)
    if bad and more:
        models += [on_model(case, rtl, pace, kind) for pace in more]
        bad, count = differences(rtl, models)
    return models, bad, count


def replay(rtl, case, kind=Model):
    """a model whose instructions and tape run on same clocks as in rtl has to agree on everything"""
    m = on_model(case, rtl, Heard(rtl.issued), kind)
    bad, count = differences(rtl, [m])
    for k, kind, who, addr, _ in rtl.asked:
        want, got = m.answers.get(k), rtl.answers.get(k)
        if None not in (want, got):
            count["exact"] += 1
            if want != got:
                bad.append(f"host {kind} of {who} {addr} at {k - rtl.zero} rtl {got} model {want}")
    odd = [re.sub(r"(?<= at )\d+", lambda at: str(int(at[0]) - rtl.zero), x) for x in m.odd]
    return m, bad + odd + paths(rtl, m.path) + [f"alive {t} could go on but never does on rtl" for t in m.stuck], count


def paths(rtl, path):
    """where a thread first runs other instructions than on rtl"""
    first = dict(path.apart)
    for (slot, c), pc in sorted(path.path.items(), key=lambda x: x[0][1]):
        first.setdefault(slot, (c, pc, "nowhere"))
    out = []
    for slot, (c, got, want) in first.items():
        before = [(k - rtl.zero, pc, "waits" if wait else "runs") for s, k, wait, pc in sorted(rtl.issued)
                  if s == slot and c - 100 <= k <= c]
        out.append(f"path {slot} at {c - rtl.zero} rtl {got} model {want}, before on rtl {before[-6:]}")
    return out
