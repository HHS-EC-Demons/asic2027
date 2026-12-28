"""one line per version and kind from files of made.py, python3 tune/sum.py files"""
import csv, math, pathlib, re, sys

files = {pathlib.Path(f).stem: list(csv.DictReader(open(f))) for f in sorted(sys.argv[1:])}
for r in (r for rows in files.values() for r in rows if rows[0]["kind"] == rows[-1]["kind"]):
    r["kind"] = re.search(r"'baud': (\d+)|$", r["how"])[1] or r["kind"]        # one line for each rate of a uart
kinds = list(dict.fromkeys(r["kind"] for rows in files.values() for r in rows))
END = 99.0


def cell(rows):
    t = sorted(float(r["ms"]) if r["verdict"] == "right" else END for r in rows)
    if not t:
        return ""
    none, wrong = (sum(r["verdict"] == v for r in rows) for v in ("undecided", "wrong"))
    mean = math.exp(sum(math.log(max(v, .02)) for v in t) / len(t))
    return f"{t[len(t) // 2]:5.2f} {t[len(t) * 9 // 10]:5.1f} {mean:5.2f} {none:2d}" + (f" W{wrong}" if wrong else "   ")


print("middle time, time of 9 in 10, geometric mean in ms, cases without a name, W wrong names")
print(f"{'':12s}", *(f"{k:>24s}" for k in ["all", *kinds]))
for name, rows in files.items():
    print(f"{name:12s}", *(f"{cell(c):>24s}" for c in [rows] + [[r for r in rows if r["kind"] == k] for k in kinds]))
for name, rows in files.items():
    if any(r["text"] for r in rows):
        print(name, "told every word", *(f"{k} {sum(r['text'] == 'whole' for r in rows if r['kind'] == k)} of {sum(r['verdict'] == 'right' for r in rows if r['kind'] == k)}" for k in kinds), sep=", ")
        for r in rows:
            if r["text"] in ("broken", "stopped"):
                print(" ", r["text"], *(r[k] for k in ("kind", "seed", "start", "free", "ms", "how")))
for name, rows in files.items():
    for r in rows:
        if r["verdict"] == "wrong":
            print("wrong", name, *r.values(), sep=", ")
for name, rows in files.items():
    print(name, "without a name", *(f"{r['kind']} {r['seed']} {r['start'][:4]} {r['free'][:5]}" for r in rows if r["verdict"] == "undecided"), sep=", ")
