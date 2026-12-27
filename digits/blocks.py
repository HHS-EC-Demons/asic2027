"""fits nets that see each map by blocks of 16 weights and drop blocks they need least, blocks.py digits.npz big.pt part parts"""

import os
import sys
import time

import numpy as np
import torch
from torch.nn.functional import cross_entropy, kl_div, log_softmax, softmax

import teach
from draw import Digits
from look import NAMES, zones
from sweep import drawn, sets

torch.set_num_threads(4)
ZONES = 16
# whole numbers a weight may be, and words for 16 of them
KINDS = {"1": ((-1, 1), 1), "1.6": ((-1, 0, 1), 2), "2": ((-3, -1, 1, 3), 2), "3": ((-3, -2, -1, 0, 1, 2, 3), 3)}


def through(new, old):
    """value of new, slope of old"""
    return old + (new - old).detach()


def near(v, kind):
    """nearest whole number of a kind"""
    if kind == "1":
        return torch.where(v >= 0, 1.0, -1.0)
    if kind == "2":
        return torch.clamp(2 * torch.floor(v / 2) + 1, -3, 3)
    top = KINDS[kind][0][-1]
    return torch.clamp(torch.round(v), -top, top)


class Blocks(torch.nn.Module):
    """weights of few bits, times a step, times a power of two for each block"""

    def __init__(self, maps, units, kind, high):
        super().__init__()
        self.kind, self.high, self.on = kind, high, False
        self.w = torch.nn.Parameter(torch.randn(units, maps, ZONES) * 0.03)
        self.step = torch.nn.Parameter(torch.tensor(0.05))
        self.register_buffer("keep", torch.ones(units, maps, 1))

    def split(self, w, s):
        """whole numbers and powers of blocks with least error"""
        best = None
        for e in range(self.high + 1):
            q = near(w / (s * 2 ** e), self.kind)
            err = ((q * s * 2 ** e - w) ** 2).sum(2, keepdim=True)
            if best is None:
                best, power = err, torch.zeros_like(err)
            else:
                power = torch.where(err < best, float(e), power)
                best = torch.minimum(err, best)
        size = 2 ** power
        return near(w / (s * size), self.kind), size, best

    def start(self, whole_steps=False):
        self.on = True
        with torch.no_grad():
            w = self.w * self.keep
            top = w.abs().max() / KINDS[self.kind][0][-1] / 2 ** self.high
            steps = [top * k / 40 for k in range(2, 60)]
            if whole_steps:
                steps = [torch.tensor(2.0 ** -k) for k in range(12)]
            self.step.data = torch.as_tensor(min(steps, key=lambda s: float((self.split(w, s)[2] * self.keep).sum())))
            self.step.requires_grad = not whole_steps

    def forward(self):
        if not self.on:
            return self.w * self.keep
        top = KINDS[self.kind][0][-1]
        s = self.step
        if s.requires_grad:
            s = through(s, s * (self.w.numel() * top) ** -0.5).abs() + 1e-6
        with torch.no_grad():
            q, size, _ = self.split(self.w, self.step.abs() + 1e-6)
        v = torch.clamp(self.w / (s * size), -top, top)
        return through(q, v) * s * size * self.keep


class Net(torch.nn.Module):
    def __init__(self, maps, hidden, kind, high):
        super().__init__()
        self.hidden = hidden
        self.u = Blocks(maps, hidden or 10, kind, high)
        self.a = torch.nn.Parameter(torch.zeros(hidden or 10))
        if hidden:
            self.scale = torch.nn.Parameter(torch.tensor(1.0))
            self.v = torch.nn.Parameter(torch.randn(10, hidden) * 0.05)
            self.vs = torch.nn.Parameter(torch.tensor(0.05))
            self.b = torch.nn.Parameter(torch.zeros(10))
        self.on = False

    def start(self):
        self.on = True
        with torch.no_grad():
            if self.hidden:
                # a shift does all scaling from here on
                self.u.w *= self.scale
                self.a *= self.scale
                self.scale.fill_(1.0)
                self.scale.requires_grad = False
                w = self.v
                steps = [w.abs().max() * k / 80 / 7 for k in range(6, 81)]
                self.vs.data = min(steps, key=lambda s: ((torch.clamp(torch.round(w / s), -7, 7) * s - w) ** 2).sum())
        self.u.start(whole_steps=self.hidden > 0)

    def top(self):
        if not self.on:
            return self.v
        s = through(self.vs, self.vs * (self.v.numel() * 7) ** -0.5).abs() + 1e-6
        v = torch.clamp(self.v / s, -7, 7)
        return through(torch.round(v), v) * s

    def forward(self, f):
        x = f @ self.u().flatten(1).T
        if not self.hidden:
            return x + self.a
        c = torch.clamp((x + self.a) * self.scale, 0, 15)
        h = through(torch.floor(c), c) if self.on else c
        return h @ self.top().T + self.b

    def worth(self, spread):
        """how much each block moves scores"""
        with torch.no_grad():
            e = ((self.u.w * spread) ** 2).sum(2)
            if self.hidden:
                e = e * (self.v ** 2).sum(0)[:, None]
            return e * self.u.keep[:, :, 0]


def fit(x, y, w, told, hidden, kind, high, maps, blocks, epochs=48, batch=2048, seed=1, lr=6e-3):
    """x holds dots of all maps in zones, maps and blocks are how many may stay"""
    torch.manual_seed(seed)
    n = x.shape[1]
    f, y, w, told = torch.from_numpy(x.reshape(len(x), -1)), torch.from_numpy(y), torch.from_numpy(w.astype(np.float32)), torch.from_numpy(told.astype(np.float32))
    spread = f[::37].float().view(-1, n, ZONES).std(0) + 1e-3
    net = Net(n, hidden, kind, high)
    # hidden sums start inside their range
    heavy = [net.u.w] + ([net.v] if hidden else [])
    light = [p for p in net.parameters() if not any(p is q for q in heavy)]
    opt = torch.optim.AdamW([{"params": heavy, "weight_decay": 1e-4}, {"params": light, "weight_decay": 0.0}], lr)
    steps = epochs * (len(f) // batch + 1)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, lr, total_steps=steps, pct_start=0.1)
    # maps go first, then blocks, then numbers get whole
    maps_from, maps_to, blocks_to, whole_at = 0.08, 0.25, 0.5, 0.5
    step = 0
    for epoch in range(epochs):
        for some in torch.randperm(len(f)).split(batch):
            at = step / steps
            if step % 50 == 0 and at >= maps_from and at < blocks_to + 0.01:
                e = net.worth(spread)
                part = min(1.0, (at - maps_from) / (maps_to - maps_from))
                left = maps + round((n - maps) * (1 - part) ** 2)
                order = e.sum(0).argsort(descending=True)
                net.u.keep[:, order[left:]] = 0
                if at >= maps_to:
                    e = net.worth(spread)
                    part = min(1.0, (at - maps_to) / (blocks_to - maps_to))
                    all_ = (hidden or 10) * maps
                    left = blocks + round((all_ - blocks) * (1 - part) ** 2)
                    if left < all_:
                        edge = e.flatten().sort(descending=True).values[left]
                        net.u.keep[:, :, 0] *= (e > edge).float()
            if not net.on and at >= whole_at:
                net.start()
            out = net(f[some].float())
            loss = 0.3 * cross_entropy(out, y[some], reduction="none", label_smoothing=0.02)
            loss = loss + 0.7 * 4 * kl_div(log_softmax(out / 2, 1), softmax(told[some] / 2, 1), reduction="none").sum(1)
            loss = (loss * w[some]).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
            step += 1
    return whole(net)


def whole(net):
    """same net in whole numbers"""
    with torch.no_grad():
        s = net.u.step.abs() + 1e-6
        if net.hidden:
            s = net.u.step
        q, size, _ = net.u.split(net.u.w, s)
        m = {"u": (q * size * net.u.keep).numpy().astype(np.int32), "a": torch.round(net.a / s).numpy().astype(np.int32), "keep": net.u.keep[:, :, 0].numpy() > 0}
        if net.hidden:
            vs = net.vs.abs() + 1e-6
            m["shift"] = int(round(-np.log2(float(s))))
            m["v"] = torch.clamp(torch.round(net.v / vs), -7, 7).numpy().astype(np.int32)
            m["b"] = torch.round(net.b / vs).numpy().astype(np.int32)
        return m


def scores(m, x):
    """only whole numbers, as in our chip"""
    s = x.reshape(len(x), -1).astype(np.int32) @ m["u"].reshape(len(m["u"]), -1).T + m["a"]
    if "v" not in m:
        return s
    return np.clip(s >> m["shift"], 0, 15) @ m["v"].T + m["b"]


def words(kind, high, hidden, maps, blocks):
    n = hidden or 10
    return blocks * (KINDS[kind][1] + (high > 0) * 2 / 16) + n * ((maps + 15) // 16) + n + (hidden * 10 / 4 + 10 if hidden else 0)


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
    x = np.minimum(zones(rows), 15)
    seen = {n: (np.minimum(z, 15), v) for n, (z, v) in tests(d).items()}
    know = teach.big()
    know.load_state_dict(torch.load(big))
    told = teach.answers(know, rows)
    print(x.shape, list(seen), flush=True)
    plans = []
    for kind, high in (("1", 0), ("1", 3), ("1.6", 0), ("1.6", 3), ("2", 0), ("2", 3), ("3", 0), ("3", 1)):
        for hidden, maps in ((0, 20), (0, 28), (10, 16), (12, 16), (14, 16), (14, 20), (14, 28), (20, 16)):
            each = KINDS[kind][1] + (high > 0) * 2 / 16
            blocks = min(int((390 - words(kind, high, hidden, maps, 0)) / each), maps * (hidden or 10))
            plans.append((kind, high, hidden, maps, blocks))
    for kind, high, hidden, maps, blocks in plans[part::parts]:
        t = time.time()
        m = fit(x, y, w, told, hidden, kind, high, maps, blocks)
        miss = misses(m, seen)
        some = [NAMES[k] for k in np.nonzero(m["keep"].any(0))[0]]
        print(f"kind {kind:3} high {high} hidden {hidden:2} maps {maps} blocks {blocks:3} words {words(kind, high, hidden, maps, blocks):4.0f} miss", " ".join(f"{v:5.2f}" for v in miss),
              f"mean {np.mean(miss):.2f}  {time.time() - t:.0f} s  kept {m['keep'].sum()} shift {m.get('shift')} {' '.join(some)}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
