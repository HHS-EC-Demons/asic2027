# SPDX-License-Identifier: Apache-2.0
"""levels of a drawn protocol as docs/describe.md has these, a port of our model in invented/, apart from our compiler

wrong() compares levels our recorder heard with an exchange as a description wants one
"""

STRAY = 0.1         # of a unit, what a level change may be off
LET = 0.25          # of a bit, what a pause may be off
LATE = 1.01         # clocks, since our recorder looks once a clock and one chip has another clock


class Wrong(Exception):
    """what is not as described"""


def turned(v, bits):
    return int(f"{v:0{bits}b}"[::-1], 2)


def check(c, words):
    """a check over pairs of a value and bits, with its highest power on top"""
    mask, r = (1 << c.bits) - 1, c.init
    for v, bits in words:
        if c.kind == "crc":
            for i in range(bits):
                top = r >> (c.bits - 1) & 1 ^ v >> (i if c.refin else bits - 1 - i) & 1
                r = (r << 1 ^ c.poly * top) & mask
        else:
            for at in range(0, bits, c.bits):
                part = v >> at & mask
                r = r + part & mask if c.kind == "sum" else r ^ part
    if c.refout:
        r = turned(r, c.bits)
    return ((-r if c.negate else r) ^ c.xor) & mask


def words(s, fields, values):
    """fields as pairs of a value and bits, with a check over those before"""
    out = []
    for f in fields:
        out += [(v if f.value is None else f.value, f.bits) for v in values[f.name]] if f.name else [(check(s.check, out), f.bits)]
    return out


def bits(s, frame):
    """in order of time, with parity and without stuffed ones"""
    out = []
    for v, n in frame:
        some = [v >> (i if s.low_first else n - 1 - i) & 1 for i in range(n)]
        out += some if s.parity is None else [*some, sum(some) + s.parity & 1]
    return out


def stuffed(s, some):
    if not s.stuff:
        return some
    out, run, last, (most, kind) = [], 0, None, s.stuff
    for b in some:
        run, last = run + 1 if b == last else 1, b
        out.append(b)
        if run == most and (kind == "equal" or b == (kind == "ones")):
            run, last = 1, 1 - b
            out.append(last)
    return out


def shapes(s, frame):
    """levels of a frame, each with units it lasts"""
    rest, out = int(s.rest), []
    if s.code == "uart":
        for v, n in frame:
            for at in range(0, n, s.char):
                c = v >> (at if s.low_first else n - s.char - at) & (1 << s.char) - 1
                out += [(1 - rest, 1), *((b if rest else 1 - b, 1) for b in bits(s, [(c, s.char)])), (rest, s.stop)]
        return out
    some = stuffed(s, bits(s, frame))
    if s.code == "pulse":
        if s.lead:
            out += [(1 - rest, s.lead[0]), (rest, s.lead[1])]
        for b in some:
            out += [(1 - rest, s.pulse[2 * b]), (rest, s.pulse[2 * b + 1])]
        return out + [(1 - rest, s.stop)] * (s.stop > 0)
    level = rest
    for b in s.lead + some:
        if s.code == "plain":
            pair = [b]
        elif s.code == "flip":
            pair = [level ^ (b == int(s.kind))]
        elif s.code == "manchester":
            pair = [b ^ (s.kind == "rise"), 1 - b ^ (s.kind == "rise")]
        else:
            pair = [1 - level, 1 - level ^ (b == int(s.kind))]
        out += [(int(v), 1) for v in pair]
        level = out[-1][0]
    return out


def moves(s, frame):
    """level changes from rest and back as units since a start and a level, and units a frame lasts"""
    out, at, level = [], 0, int(s.rest)
    for v, n in shapes(s, frame) + [(int(s.rest), 0)]:
        if v != level:
            out.append((at, v))
        at, level = at + n, v
    return out, at


class Heard:
    """changes of each wire in one recording"""

    def __init__(self, s, seen, khz):
        self.s, self.bit = s, khz * 1000 / s.rate
        self.unit = self.bit / 2 if s.code in ("clock", "manchester", "biphase") else self.bit
        self.wires = {role: [] for role in s.wires}
        self.first = {role: seen[0][1] >> i & 1 for i, role in enumerate(s.wires)}
        for (t, v), (_, was) in zip(seen[1:], seen):
            for i, role in enumerate(s.wires):
                if (v ^ was) >> i & 1:
                    self.wires[role].append((t, v >> i & 1))

    def frame(self, role, frame, what):
        """takes one frame from changes of this wire, gives clocks it starts and ends at"""
        want, units = moves(self.s, frame)
        changes = self.wires[role]
        some, changes[:] = changes[:len(want)], changes[len(want):]
        if len(some) < len(want):
            raise Wrong(f"{what} has {len(some)} level changes of {len(want)}")
        for i, ((t, v), (at, level)) in enumerate(zip(some, want)):
            if v != level:
                raise Wrong(f"{what} begins with a wrong level")
            if i:
                due = (at - want[i - 1][0]) * self.unit
                off = t - some[i - 1][0] - due
                if abs(off) > STRAY * self.unit + self.s.error * due + LATE:
                    raise Wrong(f"level change {i + 1} of {what} comes {off:.1f} clocks off")
        return some[0][0] - want[0][0] * self.unit, some[-1][0] + (units - want[-1][0]) * self.unit

    def coded(self, send, reply):
        s = self.s
        start, end = self.frame("data", send, "a request")
        if reply:
            first, last = self.frame("back" if "back" in s.wires else "data", reply, "an answer")
            pause = (first - end) / self.bit
            if not s.after[0] - LET - LATE / self.bit <= pause <= s.after[1] + LET + LATE / self.bit:
                raise Wrong(f"an answer comes after {pause:.2f} bits")
            end = last
        return start, end

    def clocked(self, send, reply):
        s, clock = self.s, self.wires["clock"]
        want, answer = bits(s, send), bits(s, reply)
        due = len(want) + (s.after[0] + len(answer) if answer else 0)
        if len(clock) != 2 * due:
            raise Wrong(f"a clock has {len(clock) / 2:g} pulses in place of {due}")
        for i, ((t, _), (was, _)) in enumerate(zip(clock[1:], clock)):
            if abs(t - was - self.unit) > (STRAY + s.error) * self.unit + LATE:
                raise Wrong(f"half a clock {i + 1} lasts {t - was} clocks in place of {self.unit:.1f}")
        takes = [t for t, _ in clock[s.kind != "first"::2]]
        self.taken("data", takes, want, "a request")
        self.taken("back" if "back" in s.wires else "data", takes[due - len(answer):], answer, "an answer")
        times = clock[0][0], clock[-1][0]
        self.wires = {role: v for role, v in self.wires.items() if role == "select"}
        return times

    def taken(self, role, takes, want, what):
        """bits of a wire at edges of a clock which take these"""
        changes, level, n = self.wires[role], self.first[role], 0       # a wire may stay at one level for a whole frame
        for i, (t, b) in enumerate(zip(takes, want)):
            while n < len(changes) and changes[n][0] <= t:
                level, n = changes[n][1], n + 1
            if level != b:
                raise Wrong(f"bit {i + 1} of {what} is wrong")
            near = min((abs(c - t) for c, _ in changes[max(0, n - 1):n + 1]), default=self.bit)
            if near < STRAY * self.bit - LATE:
                raise Wrong(f"bit {i + 1} of {what} changes {near} clocks from an edge which takes this bit")

    def selected(self, start, end):
        changes, (active, before, behind) = self.wires.pop("select"), self.s.select
        if [v for _, v in changes] != [active, not active]:
            raise Wrong(f"select changes {len(changes)} times")
        if start - changes[0][0] < (before - LET) * self.bit - LATE:
            raise Wrong(f"a request starts {(start - changes[0][0]) / self.bit:.2f} bits after select")
        if changes[1][0] - end < (behind - LET) * self.bit - LATE:
            raise Wrong(f"select ends {(changes[1][0] - end) / self.bit:.2f} bits after a last frame")


def wrong(s, sent, answer, seen, khz):
    """a reason why these levels are no such exchange, or nothing"""
    heard = Heard(s, seen, khz)
    send, reply = words(s, s.send, sent), words(s, s.reply, answer)
    try:
        times = heard.clocked(send, reply) if s.code == "clock" else heard.coded(send, reply)
        if s.select:
            heard.selected(*times)
        for role, more in heard.wires.items():
            if more:
                raise Wrong(f"{role} changes {len(more)} times behind a last frame")
    except Wrong as e:
        return str(e)
    return ""
