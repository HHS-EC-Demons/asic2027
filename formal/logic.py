"""logic between flip-flops, read from a netlist yosys wrote, to try with random levels or to hand to abc"""

import collections
import functools

Flop = collections.namedtuple("Flop", "q qn next reset first")  # nets, and its level after reset


def look(levels, table, every):
    """one truth table on many tries at once, first input is its lowest bit"""
    if not levels:
        return every if table & 1 else 0
    half = 1 << (len(levels) - 1)
    low, high = table & ((1 << half) - 1), table >> half
    if low == high:
        return look(levels[:-1], low, every)
    return (look(levels[:-1], low, every) & ~levels[-1]) | (look(levels[:-1], high, every) & levels[-1])


@functools.cache
def certain(table, n, odd):
    """truth table of whether an output is known, inputs in odd may not be and say so on one more input each"""
    out = 0
    for mix in range(1 << (n + len(odd))):
        some = [mix]
        for k, i in enumerate(odd):
            if not mix >> (n + k) & 1:
                some += [m ^ (1 << i) for m in some]
        out |= (len({table >> (m & ((1 << n) - 1)) & 1 for m in some}) == 1) << mix
    return out


class Logic:
    """each net is a number, or one of 0, 1 and x"""

    def __init__(self, module):
        self.cells = module["cells"]
        self.made = {}  # net to nets it comes from and a truth table
        self.flops = {}
        self.ins, self.outs = {}, {}  # net to name, and name to net
        self.names = collections.defaultdict(list)
        self.sure = {}  # net to a net which is high while its level is known
        for name, at in module["netnames"].items():
            for i, bit in enumerate(at["bits"]):
                if not at["hide_name"]:
                    self.names[bit].append(f"{name}[{i + at.get('offset', 0)}]" if len(at["bits"]) > 1 or "offset" in at else name)
        for name, port in module["ports"].items():
            for i, bit in enumerate(port["bits"]):
                if port["direction"] == "input":
                    self.ins[bit] = f"{name}[{i}]"
                elif port["direction"] == "output":
                    self.outs[f"{name}[{i}]"] = bit
        self.last = max(b for at in module["netnames"].values() for b in at["bits"] if isinstance(b, int))

    def add(self, pins, table):
        self.last += 1
        self.made[self.last] = pins, table
        return self.last

    def memory(self, name, pins):
        """a memory may answer anything, so both sides must give equal commands and get equal answers"""
        for pin, bits in pins.items():
            for i, bit in enumerate(bits):
                if pin == "A_DOUT":
                    self.ins[bit] = f"{name}.{pin}[{i}]"
                elif pin.startswith("A_") and pin != "A_CLK":
                    self.outs[f"{name}.{pin}[{i}]"] = bit

    def merge(self):
        """registers with one next level, one reset and one first level always agree, so a layout may keep only one"""
        def back(net):
            while net in self.made and self.made[net][1] == 0b10 and len(self.made[net][0]) == 1:
                net = self.made[net][0][0]
            return net
        twins = []
        while True:
            seen, count = {}, len(twins)
            for flop, at in list(self.flops.items()):
                kept = seen.setdefault((back(at.next), back(at.reset), at.first), flop)
                if kept != flop:
                    q = self.flops[kept].q
                    self.made[at.q] = [q], 0b10
                    self.names[q] += self.names[at.q]
                    twins.append((kept, flop))
                    del self.flops[flop]
            if len(twins) == count:
                return twins

    def tie(self, shared):
        """gives state names both sides use, a flip-flop may hold its level turned, and a second copy needs its own spot"""
        self.free = {net: (name, 0) for net, name in self.ins.items()}
        self.want = {name: (net, 0) for name, net in self.outs.items()}
        for flop, (name, turned, spot) in shared.items():
            at = self.flops[flop]
            for net, low in (at.q, turned), (at.qn, 1 - turned):
                if net is not None:
                    self.free[net] = f"{name}.now", low
            self.want[f"{spot}.next"] = at.next, turned
            self.want[f"{spot}.reset"] = at.reset, 0

    def order(self):
        """nets, each one after those it comes from"""
        out, seen = [], {"0", "1", "x", *self.free}
        for top, _ in self.want.values():
            stack = [(top, False)]
            while stack:
                net, done = stack.pop()
                if done:
                    out.append(net)
                elif net not in seen:
                    seen.add(net)
                    if net not in self.made:
                        raise SystemExit(f"FAIL nothing drives net {net} {self.names[net]}")
                    stack.append((net, True))
                    stack += [(n, False) for n in self.made[net][0]]
        return out

    def doubt(self, sure=()):
        """finds nets which may read a level nobody set, and adds logic telling when each is known"""
        self.sure = {"x": "0"} | dict(sure)
        for net in self.order():
            pins, table = self.made[net]
            odd = tuple(i for i, p in enumerate(pins) if p in self.sure)
            if odd:
                self.sure[net] = self.add([*pins, *(self.sure[pins[i]] for i in odd)], certain(table, len(pins), odd))

    def run(self, inputs, every, *more):
        """levels of all results on many tries at once, and of more nets"""
        level = {"0": 0, "1": every, "x": 0}
        for net, (name, low) in self.free.items():
            level[net] = inputs[name] ^ every * low
        self.want |= {net: (net, 0) for net in more}
        for net in self.order():
            pins, table = self.made[net]
            level[net] = look([level[p] for p in pins], table, every)
        for net in more:
            del self.want[net]
        return {name: level[net] ^ every * low for name, (net, low) in self.want.items()} | {net: level[net] for net in more}

    def write(self, f, mark):
        """logic as blif, with a mark before each net"""
        print(f".names {mark}0\n.names {mark}x\n.names {mark}1\n1", file=f)
        for net, (name, low) in self.free.items():
            print(f".names {name} {mark}{net}\n{1 - low} 1", file=f)
        for net in self.order():
            pins, table = self.made[net]
            print(".names", *(f"{mark}{p}" for p in pins), f"{mark}{net}", file=f)
            for mix in range(1 << len(pins)):
                if table >> mix & 1:
                    print("".join(str(mix >> i & 1) for i in range(len(pins))), "1", file=f)
