"""compares sizes of nets, sweep.py digits.npz part parts"""

import sys
import time

import numpy as np

import net
from draw import Digits
from look import M, NAMES, zones

ORDER = ["ink", "T", "D4", "hole", "BR", "R", "H5", "V5", "TL", "gaplu", "iDR", "iUR", "BL", "V4", "H4", "E4", "gaplru", "TR", "gapru", "gaprud"]


def sets(d):
    """places of digits to fit with, and of others to choose with"""
    uji, web, mnist, pen = d.of("uji"), d.of("web"), d.of("mnist"), d.of("pen")
    fit = {"mnist": mnist[:50000], "pen": pen[:6000], "uji": uji[d.writer[uji] < 30]}
    val = {"mnist": mnist[50000:], "pen": pen[6000:], "uji": uji[(d.writer[uji] >= 30) & (d.writer[uji] < 40)], "web": web[d.writer[web] % 2 == 0]}
    return fit, val


def made(d, some, times=(("mnist", 5, 1.0), ("pen", 30, 1.5), ("uji", 100, 1.5))):
    fit, val = sets(d)
    xs, ys, ws = [], [], []
    for name, n, weight in times:
        for k in range(n):
            xs.append(zones(d.rows(fit[name], k + 1, 1.0 if k else 0.0))[:, some])
            ys.append(d.digit[fit[name]])
            ws.append(np.full(len(fit[name]), weight))
    tests = {f"{n}{' bent' if s else ''}": (zones(d.rows(p, 99, s))[:, some], d.digit[p]) for n, p in val.items() for s in (0, 1)}
    return np.concatenate(xs), np.concatenate(ys), np.concatenate(ws), tests


def main(path, part, parts):
    d = Digits(path)
    x, y, w, tests = made(d, [NAMES.index(k) for k in ORDER])
    print(x.shape, list(tests), flush=True)
    plans = [(n, sq, 0, top, 0) for n in (6, 8, 10, 12) for sq in ("4", "3s", "3h", "2m") for top in (7, 3)]
    plans += [(n, sq, h, top, 7) for n in (6, 8, 10, 14, 20) for sq in ("4", "2m") for h in (10, 14, 20) for top in (1, 3, 7)]
    for n, sq, h, top, top2 in plans[part::parts]:
        t = time.time()
        f = net.SQUASH[sq]
        m = net.fit(f(x[:, :n]).reshape(len(x), -1), y, w, h, top, top2)
        miss = [100 * np.mean(net.scores(m, f(z[:, :n]).reshape(len(z), -1)).argmax(1) != v) for z, v in tests.values()]
        bits = np.log2(2 * top + 2)
        size = n * 16 * (h or 10) * bits / 16 + (h * 10 * np.log2(2 * top2 + 2) / 16 if h else 0)
        print(f"maps {n:2} dots {sq:2} hidden {h:2} top {top} words {size:4.0f} miss", " ".join(f"{v:5.2f}" for v in miss), f"mean {np.mean(miss):.2f}  {time.time() - t:.0f} s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
