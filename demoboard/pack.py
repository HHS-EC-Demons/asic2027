#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""makes demoboard/build, all files a Tiny Tapeout demo board needs to check our chip

python3 demoboard/pack.py
python3 demoboard/pack.py small      # one file for a copy with 2 threads in an FPGA, fpga/small.py
"""

import json
import pathlib
import random
import shutil
import sys
from array import array

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path += [str(ROOT / folder) for folder in ("tools", "signals", "board", "test")]

import asm  # noqa: E402
import cases  # noqa: E402
import checks  # noqa: E402
import model  # noqa: E402
import readers  # noqa: E402

KINDS = ["uart", "spi", "i2c", "usb", "eth", "jtag", "swd", "ps2", "can"]
MOST, LONGEST = 6000, 30        # changes and ms of one hidden device
PART, FLAG = 36, 126            # instructions of one thread in a program which computes, and a word all look at
OTHER = {("uart", 1): 742, ("uart", 2): 750, ("eth", 3): 740, ("swd", 3): 740}  # these get a name in so short a time


def outputs():
    """a program which goes one step on for each word in queue 0, through all outputs and then through inputs

    A 1 as first word of an output leaves this one out.
    """
    text = ""
    for name in [f"uo{i}" for i in range(6)] + [f"uio{i}" for i in range(8)]:
        for level in ("low", "high", "off")[:2 if name[1] == "o" else 3]:
            text += "        pull x, 0\n" + f"        bset x, 0, no_{name}\n" * (level == "low")
            text += f"        pin {name}, {level}\n"
        text += f"no_{name}:\n"
    return text + "look:   pull x, 0\n        mov x, pins\n        push 1, x\n        jmp look\n"


def numbers(rnd, shift):
    """a program whose words hold random numbers, and what it says, with shift 1 all numbers move on by a word"""
    said, text = [0] * shift, "        push 1, zero\n" * shift
    for _ in range(255):
        said.append(rnd.randrange(65536))
        reg = rnd.choice("xyzpq")
        text += f"        mov {reg}, {said[-1]}\n        push 1, {reg}\n"
    return text + "        halt\n", said


def computes(rnd, at):
    """lines of a thread which waits for a word, puts 5 numbers of its page through random steps and saves these there"""
    regs, end = "xyzpq", at + PART - 6
    text = [f"ld x, [{FLAG}]", f"bclr x, 0, {at}", f"mov h, {end}"] + [f"ld {r}, [my+{i}]" for i, r in enumerate(regs)]
    while len(text) < PART - 6:
        to, a, b, c = rnd.sample(regs, 4)
        if rnd.random() < 0.3:
            b = a if rnd.random() < 0.5 else to
        two = ["add", "sub", "and", "or", "xor", "shl", "shr", "par"]
        n, bit, far = rnd.randrange(65536), rnd.randrange(16), min(at + len(text) + rnd.randint(2, 4), end)
        text += rnd.choice([
            [f"{rnd.choice(two)} {to}, {a}, {b}"], [f"{rnd.choice(two)} {to}, {a}, {b}"], [f"{rnd.choice(two)} {to}, {a}, {b}"],
            [f"{rnd.choice(two[:5])} {to}, {a}, {n}"], [f"{rnd.choice(two[5:7])} {to}, {a}, {bit}"],
            [f"rev {to}, {a}, {bit + 1}"],
            [f"crc {a}, {rnd.choice([1, 8])}, slot{n % 2}" + rnd.choice(["", ", wide"])],
            [f"st {a}, [my+{n % 5}]", f"ld {to}, [my+{n // 5 % 5}]"], [f"and z, {a}, 3", f"ld {to}, [my+z]"],
            [f"and {a}, {b}, 3", f"{rnd.choice(['beq', 'bne', 'blt', 'bge'])} {a}, {n % 4}, {far}"],
            [f"{rnd.choice(['blt', 'bge'])} {a}, {n % 8192}, {far}"], [f"{rnd.choice(['bset', 'bclr'])} {a}, {bit}, {far}"],
            [f"mov h, {far}", f"claim {a} {rnd.choice(['set', 'clear'])} {bit}"], [f"jal {to}, {far}"],
            [f"mov {to}, {rnd.choice(['id', 'pc', 'zero', 'stat', a])}"],
            [f"and {to}, {a}, 3", f"or {to}, 1", f"xor {b}, {c}, {n}", f"add {c}, {b}", f"dec {to}, {at + len(text) + 2}"],
        ])
    return text[:PART - 6] + [f"st {r}, [my+{i}]" for i, r in enumerate(regs)] + ["halt"]


def left_by(code, begin, most, polys):
    """5 numbers which each thread leaves in its page by our software model, or none if it never ends"""
    rnd = random.Random(most)
    words = {i: rnd.randrange(65536) for i in range(512)} | {FLAG: 1}       # nobody may count on any of these
    words |= {256 + 16 * i + k: v for i, some in enumerate(begin) for k, v in enumerate(some)}
    chip = model.Model(code, words, polys, model.Timing(3, most, most))
    for i in range(len(begin)):
        chip.start(PART * i)
    chip.run(4000)
    return [None if i in chip.threads else chip.mem[256 + 16 * i:261 + 16 * i] for i in range(len(begin))]


def sums(rnd, threads):
    """a program of random steps for each thread, and 3 sets of numbers before and after"""
    polys = [rnd.getrandbits(32), rnd.getrandbits(32)]
    sets = [[[rnd.randrange(65536) for _ in range(5)] for _ in range(threads)] for _ in range(3)]
    texts, odd = [[]] * threads, range(threads)
    while odd:
        for i in odd:
            texts[i] = computes(rnd, PART * i)
        text = "\n".join(line for some in texts for line in some)
        code = asm.assemble(text, "sums", {}).code
        ends = [[left_by(code, begin, most, polys) for most in (3, 9, 20)] for begin in sets]
        odd = [i for i in range(threads) if any(one[i] is None or one[i] != some[0][i] for some in ends for one in some)]
    rules = [0] + [half for poly in polys for half in (poly & 0xFFFF, poly >> 16)]
    return packed(text, "sums") | {"rules": [rules], "sets": [[sum(begin, []), sum(some[0], [])] for begin, some in zip(sets, ends)]}


def coding(rnd, i):
    """a line coding as mode words of a thread which talks and of one which listens

    Of 7 pairs which talk at once, two leave a high level to a pull up and two send on two wires.
    """
    lsb, inv, nrzi, stuff, same = 8 * rnd.randrange(2), rnd.randrange(2), 16 * rnd.randrange(2), rnd.randrange(8), rnd.randrange(2)
    same &= stuff > 1               # a rule which stuffs after each bit never ends if a stuffed one counts too
    both, wires = lsb | nrzi | stuff << 9 | same << 12, ["pull up", "two", "one", "one", "two", "pull up", "one"][i % 7]
    if wires == "two":              # second one has each level turned
        return [wires, both | 32 | 6 * inv, both | 1 ^ inv]
    return [wires, both | (64 if wires == "pull up" else 0) | 4 * inv, both | inv]


def packed(text, name, **defs):
    prog = asm.assemble(text, name, defs)
    data = [[at, [prog.data[at]]] for at in sorted(prog.data)]
    for i in reversed(range(1, len(data))):         # words side by side go in one frame
        if data[i][0] == data[i - 1][0] + len(data[i - 1][1]):
            data[i - 1][1] += data.pop(i)[1]
    return {"code": "".join(f"{w & 0xFFFF:04x}{w >> 16:04x}" for w in prog.code), "data": data}


def hidden(kind, i):
    """a wave of one device from rest, cut after so many changes or ms, and when our chip should start"""
    seed = OTHER.get((kind, i), 700 + i)
    at, end, right, _, _ = cases.case(kind, seed, False, i % 4 == 1, LONGEST)
    at = [(clock, level & 15) for clock, level in at if clock < LONGEST * 60000]
    at = [a for a, b in zip(at, [(0, None)] + at) if a[1] != b[1]][:MOST]
    late = i % 2 * max(1, at[-1][0] // 240000)      # a quarter of this wave is over
    out, times = array("I"), [0]
    for clock, _ in at[1:]:
        times.append(max(6000 + clock, times[-1] + 2))
    times.append(times[-1] + 6000)
    for (_, level), a, b in zip(at, times, times[1:]):
        out.append(level | 2 * (b - a) - 3 << 4)
    if sys.byteorder != "little":
        out.byteswap()
    told = [readers.told([a]) for a in right]
    return {"right": told, "late": late, "words": len(out), "ms": times[-1] // 60000 + 3 - late}, out.tobytes()


def basics(threads):
    """programs which need no more than so many threads"""
    rnd = random.Random(2027)
    programs = {name: packed((HERE / f"{name}.s").read_text(), name) for name in ("slots", "pairs", "stop", "talk")}
    programs["race"] = packed((HERE / "race.s").read_text(), "race", ALL=threads)
    programs["pins"] = packed(outputs(), "pins")
    for shift in (0, 1):
        text, said = numbers(rnd, shift)
        programs[f"words{shift}"] = packed(text, "words") | {"says": said}
        programs[f"sums{shift}"] = sums(rnd, threads)
    programs["talk"]["codings"] = [coding(rnd, i) for i in range(16 * (threads // 2))]
    return programs


def small():
    """one file for a shared board, nothing in it needs a file system"""
    chip, first, more = [(HERE / name).read_text() for name in ("chip.py", "first.py", "fpga/small.py")]
    first = first.replace("from chip import Chip\n", "")
    more = "".join(line for line in more.splitlines(True) if not line.startswith("from "))
    return f"PROGRAMS = {basics(2)!r}\n" + "\n".join((chip, first, more))


def main():
    build = HERE / "build"
    if sys.argv[1:] == ["small"]:
        build.mkdir(exist_ok=True)
        (build / "small.py").write_text(small())
        return print(f"made {build}/small.py with {(build / 'small.py').stat().st_size} bytes, next run this on a board")
    shutil.rmtree(build, ignore_errors=True)
    build.mkdir()
    programs = basics(14)
    programs["nine"] = packed((ROOT / "programs/nine.s").read_text(), "nine") | {
        "rules": [readers.Nine.frames[0][1:]]}
    programs["number"] = packed((ROOT / "programs/number.s").read_text(), "number") | {
        "shown": [[name, dots.hex()] for name, dots in zip(checks.DRAWN, checks.DRAWINGS)]}
    (build / "programs.json").write_text(json.dumps(programs))
    made = [hidden(kind, i) for i in range(4) for kind in KINDS]
    (build / "cases.json").write_text(json.dumps([case for case, _ in made]))
    (build / "cases.bin").write_bytes(b"".join(data for _, data in made))
    for name in ("chip.py", "first.py"):
        shutil.copy(HERE / name, build)
    size = sum(f.stat().st_size for f in build.iterdir())
    print(f"made {len(list(build.iterdir()))} files with {size} bytes in {build}, next copy these to a board")


if __name__ == "__main__":
    main()
