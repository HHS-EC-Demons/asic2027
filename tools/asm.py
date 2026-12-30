#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""assembler, turns a .s file into instruction and data words"""

import ast
import operator
import re
import sys

SLOTS = 14      # threads of this chip, also in src/top.v and web/asm.js
REGS = {"x": 0, "y": 1, "z": 2, "p": 3, "q": 4, "io": 5, "t": 6, "h": 7, "pins": 8, "mode": 9,
        "guard": 10, "id": 11, "stat": 12, "pc": 13, "now": 14, "zero": 15}
WRITABLE = {"x", "y", "z", "p", "q", "io", "h", "pins", "mode", "guard"}
READABLE = {"x", "y", "z", "p", "q", "io", "t", "pins", "id", "stat", "pc", "now", "zero"}
SECOND = {"x", "y", "z", "p", "q", "io"}
TAKEN = {*REGS, "my"}       # no label or constant may have one of these names

ALU = {"mov": 0, "add": 1, "sub": 2, "and": 3, "or": 4, "xor": 5, "shl": 6, "shr": 7, "rev": 8,
       "par": 9}
COND = {"beq": 0, "bne": 1, "blt": 2, "bge": 3, "bset": 4, "bclr": 5, "dec": 6}
CLAIM = {"==": 0, "!=": 1, "<": 2, ">=": 3, "set": 4, "clear": 5}
TRIG = {"none": 0, "now": 1, "p": 2, "q": 3, "rise": 4, "fall": 5, "edge": 6, "high": 7}
DATA = {"put": 1, "putn": 2, "d0": 3, "d1": 4, "dz": 5, "dcopy": 6, "dflip": 7}
CLOCK = {"c0": 1, "c1": 2, "cz": 3}
CHECK = {"is0": 1, "is1": 2, "isout": 3, "ismatch": 4, "issame": 5, "isflip": 6, "ispair": 7}
MODE = {"inv_in": 1, "inv_ck": 2, "inv_out": 4, "lsb": 8, "nrzi": 16, "diff": 32, "od": 64,
        "sync": 128, "limit": 256, "same": 4096, "tape": 8192}
TAPE = {"uio0": 0, "uio4": 1, "ui0": 2, "net0": 3}
WIRES = {"none": 31}
for _i in range(8):
    WIRES[f"uio{_i}"] = _i
    WIRES[f"ui{_i}"] = 8 + _i
for _i in range(6):
    WIRES[f"uo{_i}"] = 8 + _i
for _i in range(4):
    WIRES[f"net{_i}"] = 16 + _i
    WIRES[f"tape{_i}"] = 20 + _i

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.FloorDiv: operator.floordiv, ast.Div: operator.floordiv, ast.LShift: operator.lshift,
       ast.RShift: operator.rshift, ast.BitOr: operator.or_, ast.BitAnd: operator.and_,
       ast.BitXor: operator.xor, ast.Mod: operator.mod}


class AsmError(Exception):
    pass


class Program:
    def __init__(self):
        self.code = []
        self.data = {}
        self.labels = {}
        self.names = {}
        self.lines = []
        self.starts = {}


def number(text, names):
    def walk(n):
        if isinstance(n, ast.Expression):
            return walk(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, int):
            return n.value
        if isinstance(n, ast.Name):
            if n.id in names:
                return names[n.id]
            if n.id in REGS:
                raise AsmError(f"{n.id} " + ("is a register, but a number belongs here" if n.id in READABLE else
                                             "can only be written, so keep a copy in x, y, z, p or q"))
            raise AsmError(f"unknown name {n.id}, define it with .equ or a label")
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            return OPS[type(n.op)](walk(n.left), walk(n.right))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -walk(n.operand)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Invert):
            return ~walk(n.operand)
        raise AsmError(f"cannot read number {text}")

    try:
        return walk(ast.parse(text.strip(), mode="eval"))
    except SyntaxError:
        raise AsmError(f"cannot read number {text}") from None


def fit(v, bits, what):
    if not -(1 << (bits - 1)) <= v < (1 << bits):
        raise AsmError(f"{what} {v} does not fit in {bits} bits")
    return v & ((1 << bits) - 1)


def reg(name, allowed, what):
    if name not in allowed:
        raise AsmError(f"{name} cannot be a {what}, use one of {' '.join(sorted(allowed))}")
    return REGS[name]


def event(text):
    if ":" not in text:
        raise AsmError(f"event {text.strip()} needs a trigger, such as p: get")
    trig, acts = text.split(":", 1)
    trig = trig.strip()
    if trig not in TRIG:
        raise AsmError(f"unknown trigger {trig}, use one of {' '.join(TRIG)}")
    v = TRIG[trig] << 9
    seen = set()
    for a in acts.replace(",", " ").split():
        if a == "get":
            kind, bits = "get", 1 << 8
        elif a in DATA:
            kind, bits = "data", DATA[a] << 5
        elif a in CLOCK:
            kind, bits = "clock", CLOCK[a] << 3
        elif a in CHECK:
            kind, bits = "check", CHECK[a]
        else:
            raise AsmError(f"unknown action {a}")
        if kind in seen:
            raise AsmError(f"two {kind} actions in one event, split them")
        seen.add(kind)
        v |= bits
    return v


def encode_do(rest, names):
    m = re.fullmatch(r"(\S.*?)\s*((?:\b(?:stream|now)\b\s*)*)\{(.*)\}", rest)
    if not m:
        raise AsmError("write do as do 8 { p: get } or do 8 stream { p: put ; p: get }")
    n, flags, body = number(m[1], names), m[2].split(), m[3].split(";")
    if not 1 <= n <= 16:
        raise AsmError("do count must be 1 to 16")
    if len(body) > 2:
        raise AsmError("do takes one or two events")
    a = event(body[0])
    b = event(body[1]) if len(body) == 2 else 0
    first = "now" in flags
    if (a >> 9) == 1:
        first = True
    if (a >> 9) == 0 and not first:
        raise AsmError("first event needs a trigger")
    if len(body) == 2 and (b >> 9) == 0:
        raise AsmError("second event needs a trigger")
    return first << 29 | ("stream" in flags) << 28 | (n - 1) << 24 | a << 12 | b


def split_args(rest):
    return [a.strip() for a in rest.split(",")] if rest.strip() else []


def address(text, names):
    m = re.fullmatch(r"\[(.*)\]", text.strip())
    if not m:
        raise AsmError(f"write an address as [z+1], [my+1] or [my+z], not {text}")
    parts = [p.strip() for p in m[1].split("+")]
    zed = "z" in parts
    mine = "my" in parts
    parts = [p for p in parts if p not in ("z", "my")]
    imm = number("+".join(parts), names) if parts else 0
    return zed << 16 | mine << 9 | fit(imm, 9, "address")


def branch(cond, a, imm, target, claim=0):
    imm = fit(imm, 13, "number") if imm >= 0 else fit(imm, 13, "number")
    return 2 << 30 | claim << 29 | cond << 26 | (imm >> 8) << 21 | a << 17 | (imm & 255) << 9 | target


def encode(op, rest, names):
    a = split_args(rest)

    def num(t, bits=16):
        return fit(number(t, names), bits, "number")

    def target(t):
        return num(t, 9)

    def need(n):
        if len(a) != n:
            raise AsmError(f"{op} takes {n} operands, got {len(a)}")

    if op == "do":
        return encode_do(rest, names)
    if op in ALU:
        fn = ALU[op]
        if op == "mov":
            need(2)
            if a[1] in READABLE and a[1] not in SECOND:
                # these registers only reach input a, so or with zero moves them
                return 1 << 30 | 4 << 26 | 1 << 25 | reg(a[0], WRITABLE, "target") << 21 | REGS[a[1]] << 17
            a = [a[0], "zero", a[1]]
        elif len(a) == 2:
            a = [a[0], a[0], a[1]]
        need(3)
        w = 1 << 30 | fn << 26 | reg(a[0], WRITABLE, "target") << 21 | reg(a[1], READABLE, "source") << 17
        if a[2] in SECOND:
            if op == "rev":
                raise AsmError("rev takes a fixed bit count, such as rev x, 8")
            return w | REGS[a[2]]
        if a[2] in READABLE:
            raise AsmError(f"{a[2]} can only be a first source")
        v = number(a[2], names)
        if op == "rev":
            if not 1 <= v <= 16:
                raise AsmError("rev bit count must be 1 to 16")
            v = 16 - v
        return w | 1 << 25 | fit(v, 16, "number")
    if op == "crc":
        # crc source, bits, slot, wide
        flags = a[2:] if len(a) > 2 else []
        if not 2 <= len(a) <= 4:
            raise AsmError("write crc as crc io, 8, slot1, wide")
        n = number(a[1], names)
        if n not in (1, 8):
            raise AsmError("crc takes 1 or 8 bits at a time")
        return (1 << 30 | 10 << 26 | 1 << 25 | reg(a[0], READABLE, "source") << 17 | n
                | ("slot1" in flags) << 4 | ("wide" in flags) << 5)
    if op == "ld":
        need(2)
        return 1 << 30 | 11 << 26 | 1 << 25 | reg(a[0], WRITABLE, "target") << 21 | 15 << 17 | address(a[1], names)
    if op == "st":
        need(2)
        return 1 << 30 | 12 << 26 | 1 << 25 | 15 << 21 | reg(a[0], READABLE, "source") << 17 | address(a[1], names)
    if op == "wire":
        v = {"in": 31, "ck": 31, "out": 31}
        for item in rest.replace(",", " ").split():
            k, _, name = item.partition("=")
            if k not in v or name not in WIRES:
                raise AsmError(f"cannot read {item}, write wire in=ui0 ck=ui1 out=uo0")
            v[k] = WIRES[name]
        return encode("mov", f"pins, {v['in'] | v['ck'] << 5 | v['out'] << 10}", names)
    if op == "mode":
        v = 0
        for item in rest.replace(",", " ").split():
            if item.startswith("stuff="):
                v |= num(item[6:], 3) << 9
            elif item in MODE:
                v |= MODE[item]
            else:
                raise AsmError(f"unknown mode {item}")
        return encode("mov", f"mode, {v}", names)
    if op == "guard":
        if rest.strip() == "off":
            return encode("mov", "guard, 0", names)
        w, _, lvl = rest.strip().partition(" ")
        if w not in WIRES or lvl.strip() not in ("low", "high"):
            raise AsmError("write guard uio3 high, or guard off")
        return encode("mov", f"guard, {64 | (lvl.strip() == 'high') << 5 | WIRES[w]}", names)
    if op == "dec":
        need(2)
        return branch(6, reg(a[0], WRITABLE & READABLE, "counter"), 0, target(a[1]))
    if op == "jmp":
        need(1)
        return branch(7, 15, 0, target(a[0]))
    if op in COND:
        need(3)
        return branch(COND[op], reg(a[0], READABLE, "source"), num(a[1], 13), target(a[2]))
    if op == "claim":
        p = rest.split(None, 2)
        if len(p) != 3 or p[1] not in CLAIM:
            raise AsmError("write claim x == 5, claim x != 5, claim x < 5, claim x >= 5 or claim x set 3")
        return branch(CLAIM[p[1]], reg(p[0], READABLE, "source"), num(p[2], 13), 0, 1)
    if op == "fail":
        return branch(1, 15, 0, 0, 1)
    if op in ("halt", "cut", "solo", "irq", "idle", "sync"):
        need(0)
        return 3 << 30 | {"halt": 0, "cut": 2, "solo": 3, "irq": 10, "idle": 11, "sync": 12}[op] << 26 | 15 << 21 | 15 << 17
    if op == "mark":
        need(1)
        if a[0] not in TAPE:
            raise AsmError(f"mark takes first of four wires, one of {' '.join(TAPE)}")
        return 3 << 30 | 13 << 26 | 15 << 21 | 15 << 17 | TAPE[a[0]] << 1
    if op == "rewind":
        need(1)
        n = number(a[0], names)
        if n not in (1, 2, 4, 8, 16, 32, 64, 128):
            raise AsmError("rewind speed must be 1, 2, 4, 8, 16, 32, 64 or 128")
        return 3 << 30 | 13 << 26 | 15 << 21 | 15 << 17 | n.bit_length() - 1 << 1 | 1
    if op == "fork":
        need(1)
        n = number(a[0], names)
        if not 2 <= n <= SLOTS:
            raise AsmError(f"fork count must be 2 to {SLOTS}")
        return 3 << 30 | 1 << 26 | 15 << 21 | 15 << 17 | n
    if op == "push":
        need(2)
        return 3 << 30 | 4 << 26 | 15 << 21 | reg(a[1], READABLE, "source") << 17 | num(a[0], 3)
    if op == "pull":
        need(2)
        return 3 << 30 | 5 << 26 | reg(a[0], WRITABLE, "target") << 21 | 15 << 17 | num(a[1], 3)
    if op == "pin":
        need(2)
        codes = {"low": 1, "high": 2, "off": 3}
        if a[0] not in WIRES or a[1] not in codes:
            raise AsmError("write pin uio3, low or high or off")
        return 3 << 30 | 6 << 26 | 15 << 21 | 15 << 17 | codes[a[1]] << 5 | WIRES[a[0]]
    if op == "spawn":
        need(1)
        return 3 << 30 | 7 << 26 | 15 << 21 | 15 << 17 | target(a[0])
    if op == "jr":
        a += ["0"] * (len(a) == 1)
        need(2)
        return 3 << 30 | 8 << 26 | 15 << 21 | reg(a[0], READABLE, "source") << 17 | target(a[1])
    if op == "jal":
        need(2)
        return 3 << 30 | 9 << 26 | reg(a[0], WRITABLE, "target") << 21 | 15 << 17 | target(a[1])
    raise AsmError(f"unknown instruction {op}")


def fresh(name, names):
    if name in TAKEN:
        raise AsmError(f"name {name} is reserved, pick another")
    if name in names:
        raise AsmError(f"name {name} is already defined")


def filters(cleans, names, at):
    """one thread for each clean line, which copies a wire's level to a net some clocks after an edge"""
    out = []
    for i, (no, raw, net, wire, still) in enumerate(cleans):
        fresh(f"_{net}", names)
        names[f"_{net}"] = at + len(out)
        lines = [f"wire in={wire} ck={wire} out={net}", f"mov p, {still}"]
        if i + 1 < len(cleans):
            lines += ["jmp _clean"]
        else:
            fresh("_clean", names)
            names["_clean"] = at + len(out) + 2
            lines += ["mode", "guard off", "do 1 stream now { edge: ; p: dcopy }", "sync"]
        out += [(no, raw, *line.partition(" ")[::2]) for line in lines]
    return out


def assemble(text, name="input", defs=None, first=0):
    """a program whose first instruction lies at address first, or several, each behind a line such as .program uart_tx"""
    prog = Program()
    prog.names = names = dict(defs or {})
    todo = []
    words = []
    cleans = []
    scope = ""
    for no, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        try:
            m = re.match(r"([A-Za-z_]\w*):(?!\s*(?:get|put))\s*(.*)", line)
            while m and not line.startswith("do "):
                fresh(m[1], names)
                names[m[1]] = prog.labels[scope + m[1]] = first + len(todo)
                line = m[2]
                m = re.match(r"([A-Za-z_]\w*):\s*(.*)", line)
            if not line:
                continue
            op, _, rest = line.partition(" ")
            if op == ".program":
                k = rest.strip()
                if not re.fullmatch(r"[A-Za-z_]\w*", k):
                    raise AsmError("write a name behind .program, such as .program uart_tx")
                if k in prog.starts:
                    raise AsmError(f"program {k} is already here, pick another name")
                if not prog.starts:
                    top = dict(names)       # names above hold in each program
                todo += [(*line, names) for line in filters(cleans, names, first + len(todo))]
                prog.starts[k] = prog.labels[k] = first + len(todo)
                scope, names, cleans = k + ".", dict(top), []
            elif op == ".equ":
                k, _, v = rest.strip().partition(" ")
                if k not in (defs or {}):
                    fresh(k, names)
                    names[k] = number(v, names)
            elif op == ".word":
                at, _, vals = rest.strip().partition(" ")
                words.append((no, raw, at, vals, names))
            elif op == "clean":
                a = split_args(rest)
                if len(a) != 3 or not re.fullmatch("net[0-3] (uio?[0-7]|net[0-3])", " ".join(a[:2])) or a[2] in REGS:
                    raise AsmError("write clean net0, uio2, 4 to keep pulses of up to 4 clocks out")
                if a[0] in [c[2] for c in cleans]:
                    raise AsmError(f"{a[0]} already holds another wire")
                cleans.append((no, raw, *a))
                todo.append((no, raw, "spawn", f"_{a[0]}", names))
            else:
                todo.append((no, raw, op, rest.strip(), names))
        except AsmError as e:
            raise AsmError(f"{name} line {no}, {e}") from None
    todo += [(*line, names) for line in filters(cleans, names, first + len(todo))]
    if first + len(todo) > 512:
        raise AsmError(f"{name} has {len(todo)} instructions, at most {512 - first} fit")
    for no, raw, op, rest, names in todo:
        try:
            prog.code.append(encode(op, rest, names))
            prog.lines.append((no, raw))
        except AsmError as e:
            raise AsmError(f"{name} line {no}, {e}") from None
    for no, raw, at, vals, names in words:
        try:
            base = number(at, names)
            for i, v in enumerate(vals.replace(",", " ").split()):
                prog.data[base + i] = fit(number(v, names), 16, "word")
        except AsmError as e:
            raise AsmError(f"{name} line {no}, {e}") from None
    return prog


def listing(prog):
    """what a host loads, words of code, then data as @address value, then a start of each program as >00a"""
    out = "".join(f"{w:08x}\n" for w in prog.code)
    out += "".join(f"@{k:03x} {v:04x}\n" for k, v in sorted(prog.data.items()))
    return out + "".join(f">{at:03x}\n" for at in prog.starts.values())


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit("usage asm.py program.s [out.hex]")
    try:
        with open(sys.argv[1]) as f:
            out = listing(assemble(f.read(), sys.argv[1]))
    except (OSError, AsmError) as e:
        sys.exit(f"assembly stopped, {e}")
    if len(sys.argv) == 3:
        with open(sys.argv[2], "w") as f:
            f.write(out)
    else:
        sys.stdout.write(out)


if __name__ == "__main__":
    main()
