"""compares ways to tell drawings which are no digit, tries.py digits.npz"""

import sys
import time

import numpy as np
import torch
from torch.nn.functional import cross_entropy

import choose as choose_
import net
from chip import picked, read, zones
from choose import Least
from draw import Digits, drawn, odd, sets

SHARE = {"letters": 0.2, "symbols": 0.2, "doodles": 0.2, "scribbles": 0.1, "side": 0.15}
COPIES = {"letters": 24, "symbols": 4, "doodles": 2, "scribbles": 10, "side": 8}


class Sums(net.Sums):
    """ten digits and some sums for all others, or one bare number for these"""

    def __init__(self, classes, n):
        super().__init__(n)
        self.w = torch.nn.Parameter(torch.randn(classes, n) * 0.05)
        self.extra = torch.nn.Parameter(torch.zeros(classes))
        self.bar = torch.nn.Parameter(torch.zeros(1)) if classes == 10 else None

    def forward(self, x):
        out = super().forward(x)
        return out if self.bar is None else torch.cat([out, self.bar.expand(len(x), 1)], 1)


def fit(x, y, weight, classes, epochs=24, batch=4096, seed=1, rate=8e-3, decay=1e-4):
    torch.manual_seed(seed)
    x, y, weight = torch.from_numpy(x.astype(np.float32)), torch.from_numpy(y), torch.from_numpy(weight.astype(np.float32))
    n = Sums(classes, x.shape[1])
    rest = [n.extra, n.step] + ([n.bar] if classes == 10 else [])
    opt = torch.optim.AdamW([{"params": [n.w], "weight_decay": decay}, {"params": rest, "weight_decay": 0.0}], rate)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, rate, total_steps=epochs * (len(x) // batch + 1), pct_start=0.1)
    for epoch in range(epochs):
        if epoch == epochs // 4:
            n.start()
        for some in torch.randperm(len(x)).split(batch):
            out = n(x[some])
            joined = torch.cat([out[:, :10], torch.logsumexp(out[:, 10:], 1, keepdim=True)], 1)
            loss = (cross_entropy(joined, y[some].clamp(max=10), reduction="none", label_smoothing=0.02) * weight[some]).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
    m = n.whole()
    if classes == 10:
        m["weights"] = np.concatenate([m["weights"], np.zeros((1, x.shape[1]), np.int32)])
        m["extra"] = np.append(m["extra"], round(float(n.bar.detach() / n.step.detach().abs())))
    return m


def main(path):
    begin = time.time()
    d = Digits(path)
    fit_, choose, test = sets(d)
    odd_fit, odd_test = odd(d)
    print({k: len(v) for k, v in (odd_fit | {k + " test": v for k, v in odd_test.items()}).items()}, flush=True)
    everyone = {name: np.concatenate([p[name] for p in (fit_, choose) if name in p]) for name in fit_ | choose}
    rows, y, weight = drawn(d, everyone)
    rows, y, weight = [rows], [y], [weight]
    total = weight[0].sum()
    for name, pick in odd_fit.items():
        n = COPIES[name]
        rows += [d.rows(pick, 200 + k, 1.0 if k else 0.0) for k in range(n)]
        y.append(np.full(len(pick) * n, 10))
        weight.append(np.full(len(pick) * n, total * SHARE[name] / (len(pick) * n)))
        print(name, len(pick) * n, "weight", weight[-1][0], flush=True)
    rows, y, weight = np.concatenate(rows), np.concatenate(y), np.concatenate(weight)
    x = zones(rows)
    print(len(x), "drawings to fit with", round(time.time() - begin), "s", flush=True)

    def seen(picks, seeds=(99, 100)):
        """counts of test drawings, as written and bent, on all three pads"""
        out = {}
        for name, pick in picks.items():
            if len(pick) > 4000:
                pick = np.random.default_rng(3).choice(pick, 4000, replace=False)
            times = max(1, 3000 // len(pick))
            out[name] = (np.concatenate([zones(d.rows(pick, seed + 10 * k + turn, strength, turn)) for turn in (0, 1, 2) for strength, seed in ((0.0, seeds[0]), (1.0, seeds[1])) for k in range(times if strength else 1)]),
                         np.concatenate([d.digit[pick]] * 3 * (1 + times)))
        return out

    good, bad = seen(test), seen(odd_test)
    print("test drawings ready", round(time.time() - begin), "s", flush=True)

    def tell(name, m):
        """share of digits refused and misnamed, and of others caught, for some bars"""
        w, extra, units = m["weights"], m["extra"], m["units"]
        def sums(z):
            return picked(z, units).astype(np.int32) @ w.T + extra
        def score(s):
            top = np.sort(s[:, :10], 1)
            none = s[:, 10:].max(1) if s.shape[1] > 10 else np.zeros(len(s), int)
            return top[:, -1] - none, top[:, -1] - top[:, -2]
        g = {k: (score(s := sums(z)), s[:, :10].argmax(1) == t) for k, (z, t) in good.items()}
        b = {k: score(sums(z)) for k, (z, t) in bad.items()}
        print(f"== {name}, digits right without a bar", " ".join(f"{k} {100 * r.mean():.1f}" for k, (_, r) in g.items()), flush=True)
        for label, use in (("none", lambda v, a, c: v[0] < a), ("margin", lambda v, a, c: v[1] < c), ("both", lambda v, a, c: (v[0] < a) | (v[1] < c))):
            for goal in (0.01, 0.02, 0.03):
                pools = [v for v, _ in g.values()]
                def bar(k, part):
                    return np.mean([np.quantile(v[k], part) for v in pools])
                a, c = (bar(0, goal), 0) if label == "none" else (0, bar(1, goal)) if label == "margin" else (bar(0, goal * 0.6), bar(1, goal * 0.6))
                lost = np.mean([use(v, a, c).mean() for v in pools])
                right = np.mean([(r & ~use(v, a, c)).mean() for v, r in g.values()])
                print(f"{label:6} refuses {100 * lost:4.1f}, right {100 * right:.1f}, catches", " ".join(f"{k} {100 * use(v, a, c).mean():.0f}" for k, v in b.items()), flush=True)

    tell("program as it is", read("programs/number.s"))
    least = Least(x, y, weight)
    for classes, some in ((10, 36), (11, 33), (12, 30), (14, 25), (14, 36)):
        choose_.ROWS = some
        units = least.pick()
        tell(f"{classes} sums with {some} rows", fit(picked(x, units), y, weight, classes) | {"units": units})
        print(round(time.time() - begin), "s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
