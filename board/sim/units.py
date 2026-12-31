"""a language written in units half or a third as long is still this language, so our judge has to ask our chip at equal times"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "..", d) for d in ("learn", "invented", "tools", "signals", "board")]
sys.argv = sys.argv[:1] + ["paper"]
import tracks                                                       # noqa: E402

LANGUAGES = 400


def finer(text, k):
    """each time in units of a bit rate k times as high"""
    def times(line):
        return re.sub(r"\d+", lambda m: str(int(m[0]) * k), line)

    out = []
    for line in text.splitlines():
        name, rest = line.split(None, 1)
        if name in ("code", "lead", "gap"):
            rest = times(rest)
        elif name == "rate":
            rate, error = rest.split()
            rest = f"{int(rate) * k} {error}"
        elif name == "reply":
            word, after, fields = rest.split(None, 2)
            rest = f"{word} {times(after)} {fields}"
        out.append(f"{name} {rest}")
    return "\n".join(out) + "\n"


tried = wrong = 0
for n in range(LANGUAGES):
    text = tracks.run.drawn("units", n)["text"]
    if not re.search(r"^code +pulse", text, re.M) or "\nreply" not in text:
        continue
    for k in (2, 3):
        a, b = (tracks.Server().examine(text, f"units/{n}", 0.995, t, "device") for t in (text, finer(text, k)))
        if "why" in a or "why" in b:                                # our compiler or our judge stops
            continue
        tried += 1
        if (a["clocks"], a["play"]) != (b["clocks"], b["play"]):
            wrong += 1
            if wrong < 4:
                print(f"language {n} in units {k} times finer, a run takes {b['clocks']} clocks in place of {a['clocks']}")
print(f"{tried - wrong} of {tried} finer descriptions get equal questions")
sys.exit(wrong > 0 or tried < 20)
