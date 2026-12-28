"""compares fits which also tell drawings that are no digit, tries.py digits.npz"""

import sys
import time

import numpy as np
import torch
from torch.nn.functional import cross_entropy

import net
from chip import picked, zones
from choose import Least
from draw import Digits, drawn, odd, sets

SHARE = {"letters": 0.2, "symbols": 0.2, "doodles": 0.2, "scribbles": 0.15, "side": 0.1, "words": 0.15}
COPIES = {"letters": 24, "symbols": 2, "doodles": 2, "scribbles": 10, "side": 8, "words": 8}


class Sums(net.Sums):
    """ten digits, and one bare number for all others"""

    def __init__(self, n):
        super().__init__(n)
        self.bar = torch.nn.Parameter(torch.zeros(1))

    def forward(self, x):
        return torch.cat([super().forward(x), self.bar.expand(len(x), 1)], 1)


def fit(x, y, weight, epochs=30, batch=4096, seed=1, rate=8e-3, decay=1e-4, smooth=0.02):
    torch.manual_seed(seed)
    x, y, weight = torch.from_numpy(x.astype(np.float32)), torch.from_numpy(y), torch.from_numpy(weight.astype(np.float32))
    n = Sums(x.shape[1])
    opt = torch.optim.AdamW([{"params": [n.w], "weight_decay": decay}, {"params": [n.extra, n.step, n.bar], "weight_decay": 0.0}], rate)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, rate, total_steps=epochs * (len(x) // batch + 1), pct_start=0.1)
    for epoch in range(epochs):
        if epoch == epochs // 4:
            n.start()
        for some in torch.randperm(len(x)).split(batch):
            loss = (cross_entropy(n(x[some]), y[some], reduction="none", label_smoothing=smooth) * weight[some]).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
    return n.whole() | {"bar": round(float(n.bar.detach() / n.step.detach().abs()))}


def main(path):
    begin = time.time()
    d = Digits(path)
    fit_, choose, test = sets(d)
    odd_fit, odd_test = odd(d)
    print({k: len(v) for k, v in (odd_fit | {k + " test": v for k, v in odd_test.items()}).items()}, flush=True)
    everyone = {name: np.concatenate([p[name] for p in (fit_, choose) if name in p]) for name in fit_ | choose}
    rows, y, weight = drawn(d, everyone)
    rows, y, weight = [rows], [y], [weight]
    total, own = weight[0].sum(), len(y[0])
    for name, pick in odd_fit.items():
        n = COPIES[name]
        rows += [d.rows(pick, 200 + k, 1.0 if k else 0.0) for k in range(n)]
        y.append(np.full(len(pick) * n, 10))
        weight.append(np.full(len(pick) * n, total * SHARE[name] / (len(pick) * n)))
    rows, y, weight = np.concatenate(rows), np.concatenate(y), np.concatenate(weight)
    x = zones(rows)
    print(len(x), "drawings to fit with", round(time.time() - begin), "s", flush=True)

    def seen(picks, strengths):
        out = {}
        for name, pick in picks.items():
            if len(pick) > 4000:
                pick = np.random.default_rng(3).choice(pick, 4000, replace=False)
            times = max(1, 3000 // len(pick))
            z = [(d.rows(pick, 99 + 10 * k + turn, s, turn), pick) for turn in (0, 1, 2) for s in strengths for k in range(times if s else 1)]
            r = np.concatenate([a for a, _ in z])
            out[name] = zones(r), np.concatenate([p for _, p in z]), r
        return out

    good, bent, bad = seen(test, (0.0,)), seen(test, (1.0,)), seen(odd_test, (0.0, 1.0))
    print("test drawings ready", round(time.time() - begin), "s", flush=True)

    def tell(name, m, units, more=False):
        w, extra = m["weights"], m["extra"]
        def sums(z):
            return picked(z, units).astype(np.int32) @ w.T + extra
        mine = sums(x[:own]).max(1)
        for part in (0.005, 0.01, 0.015, 0.02, 0.03):
            at = np.argsort(mine)
            bar = mine[at][np.searchsorted(np.cumsum(weight[:own][at]), part * total)]
            line = []
            for kind in (good, bent):
                named = {k: (s := sums(z), s.max(1) >= bar, s.argmax(1) == d.digit[p]) for k, (z, p, _) in kind.items()}
                line.append(" ".join(f"{k} {100 * (up & r).mean():.1f}-{100 * (~up).mean():.1f}-{100 * (up & ~r).mean():.1f}" for k, (_, up, r) in named.items()))
            caught = {k: (sums(z).max(1) < bar, p, r) for k, (z, p, r) in bad.items()}
            print(f"{name} bar {bar} fitted {m['bar']}, right-refused-wrong as written {line[0]}, bent {line[1]}, caught",
                  " ".join(f"{k} {100 * c.mean():.0f}" for k, (c, _, _) in caught.items()), flush=True)
            if more and part == 0.015:
                for k, (c, p, r) in caught.items():
                    names = np.array(d.labels)[d.digit[p]]
                    rate = sorted(((~c[names == n]).mean(), n) for n in set(names))[::-1][:24]
                    print("  missed most,", k, " ".join(f"{n} {100 * v:.0f}" for v, n in rate), flush=True)
                    some = np.nonzero(~c)[0][:: max(1, (~c).sum() // 9)][:9]
                    for i in range(16):
                        print("  ".join(format(int(r[j][i]), "016b").replace("0", ".").replace("1", "#") for j in some))
                for kind in (good, bent):
                    r = {k: (z, p, rows_) for k, (z, p, rows_) in kind.items()}
                    z, p, rows_ = (np.concatenate([r[k][i] for k in ("web", "uji", "pen")]) for i in range(3))
                    low = sums(z).max(1) < bar
                    print("  refused by digit", " ".join(f"{k} {100 * low[d.digit[p] == k].mean():.1f}" for k in range(10)))
                    some = np.nonzero(low)[0][:: max(1, low.sum() // 9)][:9]
                    print("  ", d.digit[p][some])
                    for i in range(16):
                        print("  ".join(format(int(rows_[j][i]), "016b").replace("0", ".").replace("1", "#") for j in some))

    units = Least(x, y, weight).pick()
    small = picked(x, units)
    tell("digits alone", fit(small[:own], y[:own], weight[:own]), units)
    for share in (0.5, 1.0, 2.0):
        w = np.where(y == 10, weight * share, weight)
        tell(f"share {share}", fit(small, y, w), units, share == 1.0)
        print(round(time.time() - begin), "s", flush=True)
    for name, args in (("smooth 0", {"smooth": 0.0}), ("long", {"epochs": 90, "batch": 2048}), ("long smooth 0", {"epochs": 90, "batch": 2048, "smooth": 0.0})):
        tell(name, fit(small, y, weight, **args), units)
        print(round(time.time() - begin), "s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
