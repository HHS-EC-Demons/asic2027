#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""joins programs into one chip, moves each to wires, queues and words of its own, and stops if two clash

python3 tools/join.py programs/eight.txt              # what each program takes
python3 tools/join.py programs/eight.txt eight.s      # also one text of all programs, which asm.py takes
python3 tools/join.py programs/eight.txt eight.hex    # or words for a host, as asm.py writes
"""

import os
import re
import sys

import asm

PROGRAMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "programs")
WIRES = [f"uio{i}" for i in range(8)] + [f"ui{i}" for i in range(5)] + [f"uo{i}" for i in range(6)]
NETS = [f"net{i}" for i in range(4)]
# lines which count pins by number, so a new name for a wire cannot move these
READS = re.compile(r"\b(?!bset|bclr|beq|bne|blt|bge)[a-z]+ +\w+, *(?:\w+, *)?pins\b|\b(?:bset|bclr|beq|bne|blt|bge|claim) +pins\b")
SETS = re.compile(r"\b(?:mov|ld|add|sub|and|or|xor|shl|shr|rev) +pins,")


def rewire(text, swaps):
    """swap wire names, or queues when keys are numbers"""
    text = re.sub(r"\b(push |pull \w+, |queue )(\d+)\b", lambda m: f"{m[1]}{swaps.get(int(m[2]), m[2])}", text)
    words = "|".join(k for k in swaps if isinstance(k, str))
    return re.sub(rf"\b({words})\b", lambda m: swaps[m[0]], text) if words else text


def plan(text):
    """a program in each line, then what to change in it, such as uio0=uo3 queue0=2 BOX=70

    threads=2 says how many a program takes at most, where its constants rule a fork out"""
    out = []
    for no, line in enumerate(text.splitlines(), 1):
        name, *changes = line.split("#")[0].split() or [""]
        swaps, own = {}, {}
        for change in changes:
            k, _, v = change.partition("=")
            if k in WIRES + NETS and v in WIRES + NETS:
                swaps[k] = v
            elif re.fullmatch("queue[0-7]", k) and re.fullmatch("[0-7]", v):
                swaps[int(k[5:])] = int(v)
            elif re.fullmatch(r"[A-Z]\w*|threads", k) and v.isdigit():
                own[k] = int(v)
            else:
                raise asm.AsmError(f"line {no}, cannot read {change}, write a change such as uio0=uo3, queue0=2 or BOX=70")
        if name:
            out.append((name, swaps, own))
    return out


def place(parts, defs=None):
    """each program with its first address and its text, one behind another"""
    at, out = 0, []
    for name, swaps, own in parts:
        path = os.path.join(PROGRAMS, name + ".s")
        if not os.path.exists(path):
            raise asm.AsmError(f"programs holds no {name}.s, write a name of a file there")
        with open(path) as f:
            text = f.read()
        plain = re.sub("#.*", "", text)
        if (READS.search(plain) or SETS.search(plain)) and any(k in WIRES and k != v for k, v in swaps.items()):
            raise asm.AsmError(f"{name} counts its pins by number, so its wires have to stay, move another program")
        text = rewire(text, swaps)
        out.append((at, asm.assemble(text, name, {**(defs or {}), **own}, at), text))
        at += len(out[-1][1].code)
    return out


def source(parts):
    """one text of all programs, each behind a line with its name and with its changes made"""
    out, names = [], []
    for name, swaps, own in parts:
        with open(os.path.join(PROGRAMS, name + ".s")) as f:
            text = rewire(f.read(), swaps)
        for k, v in own.items():
            text = re.sub(rf"(?m)^(\s*\.equ\s+{k}\s+)[^#\n]*?(?=\s*(?:#|$))", rf"\g<1>{v}", text)
        names.append(name)
        out.append(f".program {name}{f'_{names.count(name)}' * (names.count(name) > 1)}\n{text}")
    return "\n".join(out)


def takes(prog, text):
    """what a program uses, wires from its text and all else from its instructions"""
    t = {k: set() for k in ("drives", "hears", "pulls", "pushes", "words", "tables", "pages", "crc", "tape")}
    text = re.sub("#.*", "", text)
    clocks = re.search(r"\bc[01z]\b", text)
    for way, wire in re.findall(r"\b(in|ck|out)=(\w+)", text):
        if way == "out" or way == "ck" and (clocks or wire[:2] == "uo"):
            t["drives"].add(wire)
        if way == "in" or way == "ck" and wire[:2] != "uo":
            t["hears"].add(wire)
    t["drives"] |= set(re.findall(r"\b(?:pin|clean) +(\w+),", text))
    t["hears"] |= {w for some in re.findall(r"\bguard +(\w+) |\bclean +\w+, *(\w+)", text) for w in some}
    for wire in re.findall(r"\bmark +(\w+)", text):
        t["tape"].add(wire)
        t["hears"] |= {f"{wire[:-1]}{int(wire[-1]) + i}" for i in range(4)}
    for way in ("drives", "hears"):
        t[way] &= {*WIRES, *NETS}
    if READS.search(text) or SETS.search(text):
        t["hears"].add("more")
    t["words"] |= set(prog.data)
    spawns, copies = 0, 1
    for w in prog.code:
        kind, op = w >> 30, w >> 26 & 15
        if kind == 1 and op in (11, 12):
            t["pages" if w >> 9 & 1 else "tables" if w >> 16 & 1 else "words"].add(w & 511)
        elif kind == 1 and op == 10 and w >> 17 & 15:       # a crc of x with x only shifts
            t["crc"] |= {0, 1} if w >> 5 & 1 else {w >> 4 & 1}
        elif kind == 3 and op == 1:
            copies = max(copies, w & 15)
        elif kind == 3 and op in (4, 5):
            t["pushes" if op == 4 else "pulls"].add(w & 7)
        elif kind == 3 and op == 7:
            spawns += 1
    t["threads"] = spawns + copies
    return t


def clash(parts, placed, used):
    """what two programs both want, and a change which helps"""
    names = [name for name, *_ in parts]
    words = [u["words"] | u["tables"] for u in used]
    pages = range(256, 256 + 16 * min(sum(u["threads"] for u in used), asm.SLOTS))      # a new thread takes a lowest free slot

    def swap(k, thing, ways, some):
        """names a free wire or queue, and this one by what program k calls it before any change"""
        busy = set().union(*(u[w] for u in used for w in ways)) | {n - 128 >> 4 for w in words for n in w if 128 <= n < 256}
        own = next((a for a, b in parts[k][1].items() if b == thing), thing)
        free = next((v for v in some if v not in busy and v != own), None)
        kind = "queue" if isinstance(thing, int) else ""
        return "and no other one is free" if free is None else f"write {kind}{own}={free} behind {names[k]}"

    def move(k, n):
        """names a constant which puts a word where it is"""
        prog, text = placed[k][1:]
        said = re.findall(r"\.word +([A-Z]\w*)|\[[^\]]*?\b([A-Z]\w*)", text)
        here = {c: prog.names[c] for some in said for c in some if c and prog.names.get(c, n + 1) <= n}
        return f"write {max(here, key=here.get)}= and a free word behind {names[k]}" if here else "so leave one of these out"

    for k, b in enumerate(used):
        for i, a in enumerate(used[:k]):
            both = f"{names[i]} and {names[k]} both"
            for w in sorted(a["drives"] & b["drives"]):
                like = NETS if w in NETS else [v for v in WIRES if v[:-1] == w[:-1]]
                return f"{both} drive {w}, {swap(k, w, ('drives', 'hears'), like)}"
            for way, does in (("pushes", "push"), ("pulls", "pull")):
                for q in sorted(a[way] & b[way]):
                    return f"{both} {does} queue {q}, {swap(k, q, ('pushes', 'pulls'), range(8))}"
            for n in sorted(a["words"] & b["words"]):
                return f"{both} use data word {n}, {move(k, n)}"
            if a["tape"] and b["tape"]:
                return f"{both} record to tape, and a chip has only one"
        for i in range(len(used)):
            for n in sorted(words[i]) if i != k else ():
                q = n - 128 >> 4
                if q in b["pushes"] | b["pulls"]:
                    return (f"{names[i]} uses data word {n}, which is memory of queue {q} of {names[k]}, " +
                            swap(k, q, ("pushes", "pulls"), range(8)))
                if n in pages and b["pages"]:
                    return f"{names[i]} uses data word {n}, where {names[k]} may keep a private page, {move(i, n)}"
    if sum(u["threads"] for u in used) > asm.SLOTS:
        return f"these take up to {sum(u['threads'] for u in used)} threads and a chip has {asm.SLOTS}, so leave one program out"


def join(parts, defs=None):
    """programs with their addresses and what each takes, or an error which names a first clash"""
    placed = place(parts, defs)
    used = [takes(prog, text) for _, prog, text in placed]
    for (*_, own), u in zip(parts, used):
        u["threads"] = own.get("threads", u["threads"])
    wrong = clash(parts, placed, used)
    if wrong:
        raise asm.AsmError(wrong)
    return placed, used


def some(names):
    """wires as uio0 uio1, or words as 16 to 35, or a dash"""
    if not all(isinstance(n, int) for n in names):
        return " ".join(sorted(names)) or "-"
    runs = []
    for n in sorted(names):
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    return ", ".join(f"{a}" if a == b else f"{a} to {b}" for a, b in runs) or "-"


def table(parts, placed, used):
    """what each program takes, where more stands for wires or words which a register picks"""
    rows = [["program", "start", "instructions", "threads", "drives", "hears", "host pushes", "host pulls", "data words"]]
    for (name, *_), (at, prog, _), u in zip(parts, placed, used):
        rows.append([name, f"{at:03x}", len(prog.code), u["threads"], some(u["drives"]), some(u["hears"]), some(u["pulls"]), some(u["pushes"]),
                     " and ".join([some(u["words"])] * bool(u["words"]) + ["more"] * bool(u["tables"])) or "-"])
    wide = [max(len(str(r[i])) for r in rows) for i in range(len(rows[0]))]
    lines = ["  ".join(str(v).ljust(n) for v, n in zip(r, wide)).rstrip() for r in rows]
    for slot in 0, 1:
        both = [name for (name, *_), u in zip(parts, used) if slot in u["crc"]]
        if len(both) > 1:
            lines.append(f"{' and '.join(both)} use CRC slot {slot}, so one polynomial there has to fit all")
    wires, queues = [set().union(*(u[k] for u in used for k in ways)) for ways in (("drives", "hears"), ("pushes", "pulls"))]
    return "\n".join([*lines, "", ", ".join([
        f"{sum(len(prog.code) for _, prog, _ in placed)} of 512 instructions", f"up to {sum(u['threads'] for u in used)} of {asm.SLOTS} threads",
        f"{'at least ' * ('more' in wires)}{len(wires & set(WIRES))} of {len(WIRES)} wires", f"{len(wires & set(NETS))} of 4 nets",
        f"{len(queues)} of 8 queues"])])


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit("usage join.py plan.txt [out.s or out.hex]")
    try:
        with open(sys.argv[1]) as f:
            about = f.read()
        parts = plan(about)
        placed, used = join(parts)
    except (OSError, asm.AsmError) as e:
        sys.exit(f"joining stopped, {e}")
    print(table(parts, placed, used))
    if len(sys.argv) == 3:
        text = "".join(line + "\n" for line in about.splitlines() if line.startswith("#")) + "\n" + source(parts)
        with open(sys.argv[2], "w") as f:
            f.write(text if sys.argv[2].endswith(".s") else asm.listing(asm.assemble(text, sys.argv[1])))


if __name__ == "__main__":
    main()
