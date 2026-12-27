"""compares sizes of nets, sweep.py digits.npz big.pt part parts"""

import os
import sys
import time

import numpy as np

import net
from draw import Digits
from look import NAMES, zones

ORDER = ["ink", "T", "D4", "hole", "BR", "R", "H5", "V5", "TL", "gaplu", "iDR", "iUR", "BL", "V4", "H4", "E4", "gaplru", "TR", "gapru", "gaprud"]
KINDS = {"1": (1, True, 1), "1.6": (1, False, 2), "2": (3, True, 2), "3": (3, False, 3), "3 odd": (7, True, 3), "4": (7, False, 4)}
TIMES = (("mnist", 5, 1.0), ("pen", 30, 1.5), ("uji", 100, 1.5))


def sets(d):
    """places of digits to fit with, and of others to choose with"""
    uji, web, mnist, pen = d.of("uji"), d.of("web"), d.of("mnist"), d.of("pen")
    fit = {"mnist": mnist[:50000], "pen": pen[:6000], "uji": uji[d.writer[uji] < 30]}
    val = {"mnist": mnist[50000:], "pen": pen[6000:], "uji": uji[(d.writer[uji] >= 30) & (d.writer[uji] < 40)], "web": web[d.writer[web] % 2 == 0]}
    return fit, val


def drawn(d, times=TIMES):
    """rows of dots to fit with, digits and weights, then tests by name"""
    fit, val = sets(d)
    rows = np.concatenate([d.rows(fit[name], k + 1, 1.0 if k else 0.0) for name, n, _ in times for k in range(n)])
    y = np.concatenate([d.digit[fit[name]] for name, n, _ in times for _ in range(n)])
    w = np.concatenate([np.full(len(fit[name]) * n, weight) for name, n, weight in times])
    return rows, y, w, {f"{n}{' bent' if s else ''}": (d.rows(p, 99, s), d.digit[p]) for n, p in val.items() for s in (0, 1)}


def main(path, big, part, parts):
    d = Digits(path)
    rows, y, w, tests = drawn(d)
    some = [NAMES.index(k) for k in ORDER]
    x = zones(rows)[:, some]
    seen = {n: (zones(r)[:, some], v) for n, (r, v) in tests.items()}
    told = None
    if os.path.exists(big):
        import torch
        import teach
        know = teach.big()
        know.load_state_dict(torch.load(big))
        told = teach.answers(know, rows)
    print(x.shape, list(tests), "told" if told is not None else "", flush=True)
    plans = []
    for n in (8, 10, 12, 14, 16, 20):
        for hidden in (0, 10, 14, 20, 28):
            for kind, (top, odd, bits) in KINDS.items():
                size = n * (hidden or 10) * bits + (hidden * 10 * 4 / 16 if hidden else 0) + 10
                if 150 <= size <= 420:
                    plans += [(n, sq, hidden, kind, size, k) for sq in ("4", "3h") for k in ((0, 1) if told is not None else (0,))]
    for n, sq, hidden, kind, size, k in plans[part::parts]:
        t = time.time()
        f = net.SQUASH[sq]
        m = net.fit(f(x[:, :n]).reshape(len(x), -1), y, w, hidden, KINDS[kind][:2], told=told if k else None)
        miss = [100 * np.mean(net.scores(m, f(z[:, :n]).reshape(len(z), -1)).argmax(1) != v) for z, v in seen.values()]
        print(f"maps {n:2} dots {sq:2} hidden {hidden:2} bits {kind:5} told {k} words {size:4.0f} miss", " ".join(f"{v:5.2f}" for v in miss), f"mean {np.mean(miss):.2f}  {time.time() - t:.0f} s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
