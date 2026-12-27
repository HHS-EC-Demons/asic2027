"""fits nets whose blocks of 16 weights are shared patterns, codes.py digits.npz big.pt part parts"""

import sys
import time

import numpy as np
import torch
from torch.nn.functional import cross_entropy, kl_div, log_softmax, softmax

import teach
from blocks import KINDS, near, through
from draw import Digits, drawn, sets
from look import NAMES, zones
from net import SQUASH
from sweep import ORDER

torch.set_num_threads(4)
ZONES = 16


class Codes(torch.nn.Module):
    """each block is a sign and a power of two times one of a few patterns"""

    def __init__(self, maps, units, count, kind, high):
        super().__init__()
        self.count, self.kind, self.high, self.on = count, kind, high, False
        self.w = torch.nn.Parameter(torch.randn(units, maps, ZONES) * 0.03)
        self.p = torch.nn.Parameter(torch.zeros(count, ZONES))
        self.register_buffer("heavy", torch.ones(maps, ZONES))
        self.register_buffer("pick", torch.zeros(units, maps, dtype=torch.long))
        self.register_buffer("size", torch.ones(units, maps))
        self.step = 1.0

    def whole(self):
        return near(self.p, self.kind)

    def match(self, p, step):
        """nearest pattern, sign and power for each block, by what a change does to sums"""
        w, d = self.w.detach(), self.heavy
        both = torch.einsum("umz,mz,cz->umc", w, d, p)
        own = torch.einsum("mz,cz->mc", d, p * p)[None]
        best = None
        for e in range(self.high + 1):
            s = step * 2 ** e
            err = s * s * own - 2 * s * both.abs()
            low, at = err.min(2)
            if best is None:
                best, pick, size = low, at, torch.ones_like(low)
            else:
                better = low < best
                best, pick, size = torch.where(better, low, best), torch.where(better, at, pick), torch.where(better, 2.0 ** e, size)
        sign = torch.where(both.gather(2, pick[:, :, None])[:, :, 0] < 0, -1.0, 1.0)
        return pick, size * sign, float(best.sum())

    def refresh(self):
        self.pick, self.size, _ = self.match(self.whole().detach(), self.step)

    def start(self, steps):
        """groups blocks as they are"""
        top = KINDS[self.kind][0][-1]
        w, d = self.w.detach(), self.heavy
        flat = w.flatten(0, 1)
        best = None
        for step in steps:
            for seed in range(2):
                some = torch.multinomial((flat ** 2).sum(1) + 1e-9, min(self.count, len(flat)), replacement=False)
                p = flat[some] / flat[some].abs().max(1, keepdim=True).values * top * 0.8
                p = torch.cat([p, torch.randn(self.count - len(p), ZONES)]) if len(p) < self.count else p
                for turn in range(25):
                    q = near(p, self.kind) if turn > 10 else p
                    pick, size, err = self.match(q, step)
                    up = torch.zeros_like(p).index_add_(0, pick.flatten(), (w * d[None] * size[:, :, None] * step).flatten(0, 1))
                    low = torch.zeros_like(p).index_add_(0, pick.flatten(), (d[None] * (size[:, :, None] * step) ** 2).flatten(0, 1))
                    new = torch.clamp(up / (low + 1e-6), -top - 0.4, top + 0.4)
                    p = torch.where(low.sum(1, keepdim=True) > 0, new, p + torch.randn_like(p) * 0.3)
                err = self.match(near(p, self.kind), step)[2]
                if best is None or err < best[0]:
                    best = err, step, p.clone()
        _, self.step, self.p.data = best
        self.on = True
        self.refresh()

    def forward(self):
        if not self.on:
            return self.w
        top = KINDS[self.kind][0][-1]
        p = torch.clamp(self.p, -top - 0.5, top + 0.5)
        w = self.step * self.size[:, :, None] * through(self.whole(), p)[self.pick]
        return w + (self.w - self.w.detach())


class Net(torch.nn.Module):
    def __init__(self, maps, hidden, count, kind, high, dense=None):
        super().__init__()
        self.hidden, self.on = hidden, False
        self.u = Codes(maps, hidden or 10, count, kind, high)
        self.a = torch.nn.Parameter(torch.zeros(hidden or 10))
        if hidden:
            self.scale = torch.nn.Parameter(torch.tensor(1.0))
            self.v = torch.nn.Parameter(torch.randn(10, hidden) * 0.05)
            self.vs = torch.nn.Parameter(torch.tensor(0.05))
            self.b = torch.nn.Parameter(torch.zeros(10))

    def start(self):
        self.on = True
        with torch.no_grad():
            if self.hidden:
                self.u.w *= self.scale
                self.a *= self.scale
                self.scale.fill_(1.0)
                self.scale.requires_grad = False
                w = self.v
                steps = [w.abs().max() * k / 80 / 7 for k in range(6, 81)]
                self.vs.data = min(steps, key=lambda s: ((torch.clamp(torch.round(w / s), -7, 7) * s - w) ** 2).sum())
                self.u.start([2.0 ** -k for k in range(-3, 7)])
            else:
                top = float(self.u.w.abs().max()) / KINDS[self.u.kind][0][-1] / 2 ** self.u.high
                self.u.start([top * k / 10 for k in (2, 3, 4, 5, 6, 8, 10)])

    def forward(self, f):
        x = f @ self.u().flatten(1).T + self.a
        if not self.hidden:
            return x
        c = torch.clamp(x * self.scale, 0, 15)
        if not self.on:
            return c @ self.v.T + self.b
        s = through(self.vs, self.vs * (self.v.numel() * 7) ** -0.5).abs() + 1e-6
        v = torch.clamp(self.v / s, -7, 7)
        return through(torch.floor(c), c) @ (through(torch.round(v), v) * s).T + self.b


def fit(x, y, w, told, hidden, count, kind, high, epochs=40, batch=2048, seed=1, lr=6e-3, lean=0.7, tight=0.0):
    """x holds small whole numbers, lean tells how much a big net counts"""
    torch.manual_seed(seed)
    n = x.shape[1]
    f, y, w, told = torch.from_numpy(x.reshape(len(x), -1)), torch.from_numpy(y), torch.from_numpy(w.astype(np.float32)), torch.from_numpy(told.astype(np.float32))
    net = Net(n, hidden, count, kind, high)
    some = f[::37].float()
    net.u.heavy = some.var(0).view(n, ZONES) + 0.02
    heavy, light = [net.u.w] + ([net.v] if hidden else []), [net.a] + ([net.scale, net.vs, net.b] if hidden else [])
    opt = torch.optim.AdamW([{"params": heavy, "weight_decay": 1e-4}, {"params": light, "weight_decay": 0.0}, {"params": [net.u.p], "weight_decay": 0.0, "lr": lr * 5}], lr)
    steps = epochs * (len(f) // batch + 1)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, [lr, lr, lr * 5], total_steps=steps, pct_start=0.1)
    step = 0
    for epoch in range(epochs):
        for some in torch.randperm(len(f)).split(batch):
            if count:
                if not net.on and step >= steps * 0.3:
                    net.start()
                if net.on and step % 20 == 0 and step < steps * 0.8:
                    net.u.refresh()
            out = net(f[some].float())
            loss = (1 - lean) * cross_entropy(out, y[some], reduction="none", label_smoothing=0.02)
            if lean:
                loss = loss + lean * 4 * kl_div(log_softmax(out / 2, 1), softmax(told[some] / 2, 1), reduction="none").sum(1)
            loss = (loss * w[some]).mean()
            if hidden and tight and not net.on:
                loss = loss + tight * (net.u.w ** 2).sum()
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
            step += 1
    return whole(net)


def whole(net):
    """same net in whole numbers"""
    with torch.no_grad():
        s = net.u.step
        if net.u.on:
            p = net.u.whole()
            m = {"u": (net.u.size[:, :, None] * p[net.u.pick]).numpy().astype(np.int32), "a": torch.round(net.a / s).numpy().astype(np.int32), "s": s,
                 "p": p.numpy().astype(np.int32), "pick": net.u.pick.numpy(), "size": net.u.size.numpy().astype(np.int32)}
        else:
            m = {"u": net.u.w.numpy(), "a": net.a.numpy(), "s": float(net.scale) if net.hidden else 1.0}
        if net.hidden:
            vs = net.vs.abs() + 1e-6
            m["v"] = torch.clamp(torch.round(net.v / vs), -7, 7).numpy().astype(np.int32) if net.u.on else net.v.numpy()
            m["b"] = torch.round(net.b / vs).numpy().astype(np.int32) if net.u.on else net.b.numpy()
        return m


def scores(m, x):
    s = x.reshape(len(x), -1).astype(m["u"].dtype) @ m["u"].reshape(len(m["u"]), -1).T + m["a"]
    if "v" not in m:
        return s
    h = np.clip(s * m["s"], 0, 15)
    return (np.floor(h) if "p" in m else h) @ m["v"].T + m["b"]


def words(hidden, maps, count, kind, high):
    n = hidden or 10
    bits = np.ceil(np.log2(max(count, 1))) + 1 + (0 if high == 0 else 1 if high == 1 else 2)
    return count * KINDS[kind][1] + n * maps * bits / 16 + n + (hidden * 10 / 4 + 10 if hidden else 0)


def tests(d):
    """bent ones many times, so few writers still give a steady number"""
    _, val = sets(d)
    out = {}
    for n, p in val.items():
        times = {"mnist": 1, "pen": 4}.get(n, 12)
        out[n] = zones(d.rows(p)), d.digit[p]
        out[n + " bent"] = np.concatenate([zones(d.rows(p, 99 + k, 1.0)) for k in range(times)]), np.tile(d.digit[p], times)
    return out


def misses(m, seen):
    return [100 * np.mean(scores(m, z).argmax(1) != v) for z, v in seen.values()]


def main(path, big, part, parts):
    d = Digits(path)
    rows, y, w, _ = drawn(d)
    some = [NAMES.index(k) for k in ORDER]
    x = np.minimum(zones(rows), 15)[:, some]
    seen = {n: (np.minimum(z, 15)[:, some], v) for n, (z, v) in tests(d).items()}
    know = teach.big()
    know.load_state_dict(torch.load(big))
    told = teach.answers(know, rows)
    print(x.shape, list(seen), flush=True)
    plans = []
    # what a big net adds, and how much sharing costs
    for lean in (0.0, 0.7):
        plans += [(14, "4", 14, 0, "3", 0, lean), (20, "4", 14, 0, "3", 0, lean), (14, "4", 0, 0, "3", 0, lean), (20, "4", 0, 0, "3", 0, lean), (14, "4", 14, 32, "3", 2, lean), (14, "4", 14, 32, "2", 2, lean), (14, "4", 0, 32, "3", 2, lean)]
    for maps, code in ((14, "4"), (20, "4"), (20, "2m")):
        for hidden in (0, 10, 14, 20, 28):
            for count, kind in ((16, "3"), (24, "3"), (32, "3"), (48, "3"), (32, "2"), (64, "2"), (32, "1.6"), (64, "1.6")):
                size = words(hidden, maps, count, kind, 2)
                if 230 <= size <= 400:
                    plans.append((maps, code, hidden, count, kind, 2, 0.0))
    if part == 0:
        print(len(plans), "plans")
    for maps, code, hidden, count, kind, high, lean in plans[part::parts]:
        t = time.time()
        f = SQUASH[code]
        m = fit(f(x[:, :maps]), y, w, told, hidden, count, kind, high, lean=lean)
        miss = misses(m, {n: (f(z[:, :maps]), v) for n, (z, v) in seen.items()})
        print(f"codes maps {maps} dots {code:2} hidden {hidden:2} count {count:2} kind {kind:3} high {high} told {lean} words {words(hidden, maps, count, kind, high):4.0f} miss", " ".join(f"{v:5.2f}" for v in miss),
              f"mean {np.mean(miss):.2f}  {time.time() - t:.0f} s  step {m['s']:.3f}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
