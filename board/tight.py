# SPDX-License-Identifier: Apache-2.0
"""tight programs of our compiler on a board, each against our player over wires inside our fpga

our compiler writes such a program only where no simpler one is quick enough, and it needs each clock our chip can give one thread.
so two of these never fit on one chip, and our chip takes one side while our player is another side, as a true description has it
and with a clock as far off as this protocol allows. learn/tracks.py judges each level change, its time and each word a host gets,
as check learn does. meanwhile our host reads memory of our chip, and each of its turns may cost a program one clock
"""

import collections
import csv

import asm
import ears

SEED = "wire1"                  # of a draw nobody used before, tight.csv has all its numbers with a tight program
SIDES = {"controller": "controllers", "device": "devices"}
JUDGES = 3                      # processes which write programs and plan exams while our board plays
WORD = 3 * ears.BYTE            # clocks between two words our host reads
READS = 400                     # most of these in one run, since our bridge holds 2,048 bytes
PLACES = 64                     # first words of memory, where no program writes
CONTROL = 10                    # one side of so many plays twice more, against a player with one wrong detail and while other threads take its clocks
CROWD, LAST = 8, 511            # so many threads, each goes round in our last instruction
LOOP = asm.assemble("halt\n" * LAST + "loop: jmp loop").code[LAST]
Known = collections.namedtuple("Known", "number code rate controller device sums")              # a row of tight.csv
Row = collections.namedtuple("Row", "number side code rate verdict control crowd exchanges words runs reads sum why")


def rows(text):
    """number of a protocol with what our compiler made of it"""
    return {int(r["number"]): Known(**r) for r in csv.DictReader(text.splitlines())}


class Wires(ears.Ears):
    """our chip between our player and our recorder, while our host reads memory"""

    def __init__(self, b, log):
        super().__init__(b, log, None)
        self.crowd = False

    def begin(self, crowd):
        """counts for one side, and whether other threads take its clocks"""
        self.crowd, self.played, self.read, self.off = crowd, 0, 0, ""

    def code(self, words):
        super().code(words)
        if self.crowd:
            self.b.send([0x10, *(2 * LAST).to_bytes(2, "big")], [LOOP & 0xFFFF, LOOP >> 16])

    def once(self, q, data, poly):
        """a run with as many reads as fit into it, or none if our host has to take words meanwhile"""
        self.played += 1
        self.now = 0 if q["count"] > ears.QUEUE else min(READS, q["clocks"] // WORD)
        self.image = dict(enumerate(data[0][1][:PLACES], data[0][0]))
        return super().once(q, data, poly)

    def asked(self, some):
        if self.crowd:                          # right behind a reset, before our program starts
            some[2:2] = [ears.framed(0x60, *LAST.to_bytes(2, "big"))] * CROWD
        n = self.now
        got = super().asked(some + [ears.framed(0x30, 0, 0, *bytes(3 * n))] * (n > 0))
        for i, word in enumerate(zip(*[iter(got[len(got) - 3 * n:])] * 3)):
            due = self.image.get(i)
            if due is not None and word != (word[0] | 1, due >> 8, due & 255) and not self.off:
                self.off = f"our host read {bytes(word).hex()} at {i} in place of {due:04x}"
        self.read += n
        return got


class Play:
    """one side after another, each with a line in our raw log"""

    def __init__(self, r, root, env, known):
        self.r, self.log, self.known = r, r.log, known
        self.salt = f"{r.rnd.randrange(1 << 32):08x}"           # behind all words, pauses and clocks of this run
        self.todo = [(n, side) for n in self.chosen(r.numbers) for side in SIDES if getattr(known[n], side) == "tight"]
        if r.real:
            r.rnd.shuffle(self.todo)                            # so a run which ends early still has some of each kind
        self.judges = [ears.Truth(root, env) for _ in range(JUDGES)]
        self.wires, self.rows = Wires(r.b, r.log), []
        self.log("protocols drawn from", SEED, "with words drawn from", self.salt)

    def close(self):
        for judge in self.judges:
            judge.close()

    def chosen(self, words):
        """numbers such as 3,17, or a part such as 1/4 of all, and a simulation plays few if nobody names any"""
        if words and "/" not in words:
            return [int(n) for n in words.split(",")]
        part, parts = map(int, (words or "1/1").split("/"))
        return list(self.known)[part - 1::parts][:None if words else self.r.few(None, 4)]

    def play(self, over):
        """goes through all sides until over() says time is up, while other judges already write next programs"""
        left, ahead, free = collections.deque(self.todo), collections.deque(), collections.deque(self.judges)
        while (left or ahead) and not over():
            while left and free:
                judge = free.popleft()
                judge.post("tight", seed=SEED, n=left[0][0], role=left[0][1], salt=self.salt)
                ahead.append((*left.popleft(), judge))
            n, side, judge = ahead.popleft()
            self.keep(self.judged(n, side, judge))
            free.append(judge)

    def once(self, n, side, judge, wrong=False, crowd=False):
        """an exam, once more from its start if our serial line loses a byte, and a first one has its question out already"""
        out = not wrong and not crowd

        def step():
            nonlocal out
            q, out = judge.take() if out else judge.ask("tight", seed=SEED, n=n, role=side, salt=self.salt, wrong=wrong), False
            self.wires.begin(crowd)
            return q, self.wires.runs(judge, q)

        return self.wires.safe(step)

    def hurt(self, *side, **how):
        """what goes wrong in a play which should not go well, or nothing"""
        try:
            return self.once(*side, **how)[1]["why"]
        except ears.Broken as e:
            return str(e)

    def judged(self, n, side, judge):
        """a row for one side, where each tenth side which went well also has to fail against a player with one wrong detail"""
        known, control, crowd, q = self.known[n], "", "", {}
        try:
            q, end = self.once(n, side, judge)
            why = end["why"] or self.wires.off
            verdict = "right" if not why else "stopped" if "sum" not in q else "missing" if end.get("missing") else "wrong"
            played, read = self.wires.played, self.wires.read
            if verdict == "right" and len(self.rows) % CONTROL == 0:
                seen, late = (self.hurt(n, side, judge, **how) for how in ({"wrong": True}, {"crowd": True}))
                control, crowd = "noticed" if seen else "missed", "late" if late else "quick"
                self.log(n, side, "against one wrong detail,", seen or "NOT NOTICED")
                self.log(n, side, f"beside {CROWD} more threads,", late or "still quick enough")
        except ears.Broken as e:
            verdict, why, played, read = "broken", str(e), 0, 0
        return Row(n, side, known.code, known.rate, verdict, control, crowd, q.get("exchanges", 0), q.get("passed", 0), played, read,
                   q.get("sum", ""), why)

    def keep(self, row):
        self.rows.append(row)
        self.log(*(f"{k} {v}" for k, v in row._asdict().items() if v != ""))

    # ---- what came out ----
    def count(self, verdict):
        return sum(row.verdict == verdict for row in self.rows)

    def others(self):
        """sides whose program is another one than our list foretold"""
        return [row for row in self.rows if row.sum and row.sum not in self.known[row.number].sums.split("/")]

    def right(self):
        return self.rows and self.count("right") == len(self.todo) and not self.others() and not any(row.control == "missed" for row in self.rows)

    def said(self):
        controls, some = [row.control for row in self.rows if row.control], {row.number for row in self.rows}
        none = sum(getattr(self.known[n], side) == "stopped" for n in some for side in SIDES)
        parts = [f"{self.count('right')} of {len(self.todo)} tight programs right for {len(some)} protocols"]
        parts += [f"{self.count('wrong')} wrong, {self.count('missing')} missing, {none + self.count('stopped')} sides stopped by our compiler"]
        parts += [f"{n} {what}" for n, what in ((self.count("broken"), "broken"), (len(self.todo) - len(self.rows), "not reached"),
                                                (len(self.others()), "other programs than foretold")) if n]
        return ", ".join([*parts, f"{controls.count('noticed')} of {len(controls)} wrong details noticed",
                          f"{sum(row.crowd == 'late' for row in self.rows)} of {len(controls)} too slow beside {CROWD} more threads",
                          f"{sum(row.exchanges for row in self.rows):,} exchanges with {sum(row.words for row in self.rows):,} words",
                          f"{sum(row.reads for row in self.rows):,} words read meanwhile"])

    def table(self):
        """a line for each kind of protocol, then one for each side which went wrong"""
        kinds = collections.Counter((row.code, row.side, row.verdict == "right") for row in self.rows)
        out = []
        for code in sorted({code for code, *_ in kinds}):
            all_ = [(name, kinds[code, side, True], kinds[code, side, True] + kinds[code, side, False]) for side, name in SIDES.items()]
            out.append(f"{code:10} " + ", ".join(f"{good} of {n} {name}" for name, good, n in all_ if n))
        return out + [f"{row.number} {row.side} {row.verdict}, {row.why[:150]}" for row in self.rows if row.verdict != "right"]
