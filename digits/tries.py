"""compares ways to store weights and to tell drawings that are no digit, tries.py digits.npz part"""

import sys
import time

import numpy as np
import torch
from torch.nn.functional import cross_entropy

import choose
from chip import ALL, kinds, njit, picked, prange, zones
from choose import Least
from draw import Digits, drawn, odd, sets
from net import through

SHARE = {"letters": 0.2, "symbols": 0.2, "doodles": 0.2, "scribbles": 0.15, "side": 0.1, "words": 0.15}
COPIES = {"letters": 24, "symbols": 2, "doodles": 2, "scribbles": 10, "side": 8, "words": 8}
torch.set_num_threads(4)
begin = time.time()


class Sums(torch.nn.Module):
    """ten digits, some sums for no digit, and one bare number for no digit, weights are a step times one of 2 to a power of bits levels"""

    def __init__(self, n, more, bits):
        super().__init__()
        self.w = torch.nn.Parameter(torch.randn(10 + more, n) * 0.05)
        self.extra = torch.nn.Parameter(torch.zeros(10 + more))
        self.bar = torch.nn.Parameter(torch.zeros(1))
        self.step = torch.nn.Parameter(torch.tensor(0.05))
        self.top, self.on = (2 ** bits - 1) / 2 if bits else None, False

    def near(self, v):
        """nearest level, all lie between two whole numbers"""
        return torch.clamp(torch.floor(v) + 0.5, -self.top, self.top)

    def start(self):
        if self.top is None:
            return
        self.on = True
        w = self.w.detach()
        steps = [w.abs().max() * k / 80 / self.top for k in range(6, 121)]
        self.step.data = min(steps, key=lambda s: ((self.near(w / s) * s - w) ** 2).sum())

    def weights(self):
        w = self.w
        if self.on:
            s = through(self.step, self.step * (w.numel() * self.top) ** -0.5).abs() + 1e-6
            v = torch.clamp(w / s, -self.top, self.top)
            w = through(self.near(v), v) * s
        return w

    def split(self, x):
        s = x @ self.weights().T + self.extra
        return s[:, :10], torch.cat([s[:, 10:], self.bar.expand(len(x), 1)], 1)

    def forward(self, x):
        digits, none = self.split(x)
        return torch.cat([digits, none.logsumexp(1, True)], 1)


class Two(torch.nn.Module):
    """counts go to some threads in between, each passes on a number from 0 to 15, then ten digits and none add these up"""

    def __init__(self, x, hidden, bits, shift, last=4):
        super().__init__()
        n = x.shape[1]
        self.a = torch.nn.Parameter(torch.randn(hidden, n) * 0.4)
        self.b = torch.nn.Parameter(torch.rand(hidden) * 8)
        self.c = torch.nn.Parameter(torch.randn(11, hidden) * 1.5)
        self.d = torch.nn.Parameter(torch.zeros(11))
        self.heat = torch.nn.Parameter(torch.tensor(0.0))
        self.register_buffer("mean", x[:200000].float().mean(0))
        self.top, self.last, self.part, self.on = (2 ** bits - 1) / 2 if bits else None, (2 ** last - 1) / 2 if last else None, 2.0 ** shift, False

    def start(self):
        self.on = True

    def near(self, v, top):
        if top is None:
            return v
        v = torch.clamp(v, -top, top)
        return through(torch.clamp(torch.floor(v) + 0.5, -top, top), v) if self.on else v

    def forward(self, x):
        w = self.near(self.a, self.top)
        b = self.b * self.part - w @ self.mean
        if self.on:
            b = through(torch.round(b), b)
        h = torch.clamp((x @ w.T + b) / self.part, 0, 15.99)
        if self.on:
            h = through(torch.floor(h), h)
        heat = 0.05 * torch.exp(self.heat)
        return h @ self.near(self.c, self.last).T * heat + self.d

    def split(self, x):
        s = self(x)
        return s[:, :10], s[:, 10:]


class Tiles(torch.nn.Module):
    """same small weights look at each part of a drawing in turn, layers are high,wide,out,bits,shift and a last one is only bits"""

    def __init__(self, x, plan):
        super().__init__()
        *layers, last = plan.split("/")
        self.layers, deep, side, seen = [], 14, (4, 4), x[:200000].float().mean((0, 2, 3))
        self.w, self.b = torch.nn.ParameterList(), torch.nn.ParameterList()
        for layer in layers:
            high, wide, out, bits, shift = (int(v) for v in layer.split(","))
            place = torch.arange(side[0] * side[1]).view(side)
            at = torch.stack([place[r:r + high, c:c + wide].flatten() for r in range(side[0] - high + 1) for c in range(side[1] - wide + 1)])
            side = side[0] - high + 1, side[1] - wide + 1
            w = torch.randn(out, deep * high * wide) * (0.5 if deep == 14 else 0.7)
            self.w.append(torch.nn.Parameter(w))
            mean = seen.repeat_interleave(high * wide) if deep == 14 else torch.full((deep * high * wide,), 4.0)
            self.b.append(torch.nn.Parameter(torch.rand(out) * 8 - (w @ mean) / 2 ** shift))
            self.layers.append((at, (2 ** bits - 1) / 2 if bits else None, 2.0 ** shift))
            deep = out
        n = deep * side[0] * side[1]
        self.c, self.d = torch.nn.Parameter(torch.randn(11, n) * 0.7), torch.nn.Parameter(torch.zeros(11))
        self.heat, self.last, self.on = torch.nn.Parameter(torch.tensor(0.0)), (2 ** int(last) - 1) / 2 if int(last) else None, False
        self.bits = sum(w.numel() * int(p.split(",")[3]) for w, p in zip(self.w, layers)) + self.c.numel() * int(last) + 16 * (sum(len(b) for b in self.b) + 11)

    def start(self):
        self.on = True

    def near(self, v, top):
        if top is None:
            return v
        v = torch.clamp(v, -top, top)
        return through(torch.clamp(torch.floor(v) + 0.5, -top, top), v) if self.on else v

    def forward(self, x):
        x = x.flatten(2)
        for w, b, (at, top, part) in zip(self.w, self.b, self.layers):
            b = b * part
            if self.on:
                b = through(torch.round(b), b)
            h = x[:, :, at].transpose(1, 2).flatten(2)  # drawing, place, kind and part of it
            h = torch.clamp((h @ self.near(w, top).T + b) / part, 0, 15.99)
            x = (through(torch.floor(h), h) if self.on else h).transpose(1, 2)
        return x.flatten(1) @ self.near(self.c, self.last).T * 0.05 * torch.exp(self.heat) + self.d

    def split(self, x):
        s = self(x)
        return s[:, :10], s[:, 10:]


@njit(cache=True, parallel=True)
def fine(rows):
    """whether a kind of dot is in each square of two by two dots, a byte for eight squares beside each other"""
    out = np.zeros((len(rows), 14, 8), np.uint8)
    for n in prange(len(rows)):
        r = [int(v) for v in rows[n]] + [0, 0]
        up, down = 0, [0] * 16
        for i in range(14, -1, -1):
            down[i] = down[i + 1] | r[i + 1]
        for i in range(16):
            dots = kinds(r, i, up, down[i])
            for k in range(14):
                x = int(dots[k]) & ALL
                for c in range(8):
                    if x >> 14 - 2 * c & 3:
                        out[n, k, i >> 1] |= 128 >> c
            up |= r[i]
    return out


class Stack(torch.nn.Module):
    """layers are side,step,edge,out,bits,shift,most and a last one is only bits, first sees dots or fine kinds"""

    def __init__(self, first, plan, deep, side):
        super().__init__()
        *layers, last = plan.split("/")
        self.layers, self.w, self.b, self.bits, seen = [], torch.nn.ParameterList(), torch.nn.ParameterList(), 0, first.float().mean((0, 2, 3))
        for layer in layers:
            high, step, edge, out, bits, shift, most = (int(v) for v in layer.split(","))
            w = torch.randn(out, deep, high, high) * 0.6
            mean = (w.sum((2, 3)) * seen).sum(1)
            self.w.append(torch.nn.Parameter(w))
            self.b.append(torch.nn.Parameter(torch.rand(out) * most / 2 - mean / 2 ** shift))
            self.layers.append((step, edge, (2 ** bits - 1) / 2 if bits else None, 2.0 ** shift, most))
            self.bits += w.numel() * bits + 16 * out
            side, deep, seen = (side + 2 * edge - high) // step + 1, out, torch.full((out,), most / 4)
        n = deep * side * side
        self.c, self.d = torch.nn.Parameter(torch.randn(11, n) * 0.7), torch.nn.Parameter(torch.zeros(11))
        self.bits += n * 11 * int(last) + 16 * 11
        self.heat, self.last, self.on = torch.nn.Parameter(torch.tensor(0.0)), (2 ** int(last) - 1) / 2 if int(last) else None, False

    start, near = Tiles.start, Tiles.near

    def forward(self, x):
        for w, b, (step, edge, top, part, most) in zip(self.w, self.b, self.layers):
            b = b * part
            if self.on:
                b = through(torch.round(b), b)
            h = torch.clamp(torch.nn.functional.conv2d(x, self.near(w, top), b, step, edge) / part, 0, most + 0.99)
            x = through(torch.floor(h), h) if self.on else h
        return x.flatten(1) @ self.near(self.c, self.last).T * 0.05 * torch.exp(self.heat) + self.d

    split = Tiles.split


class Net(torch.nn.Module):
    """far more than our chip could hold, shows how much these dots can tell at all"""

    def __init__(self):
        super().__init__()
        c = torch.nn.Conv2d
        self.go = torch.nn.Sequential(c(1, 24, 3, padding=1), torch.nn.ReLU(), c(24, 48, 3, 2, 1), torch.nn.ReLU(), c(48, 64, 3, 2, 1), torch.nn.ReLU(),
                                      torch.nn.Flatten(), torch.nn.Linear(1024, 128), torch.nn.ReLU(), torch.nn.Linear(128, 11))

    def forward(self, x):
        return self.go(x)

    def split(self, x):
        s = self(x)
        return s[:, :10], s[:, 10:]


def train(n, x, y, weight, epochs, batch, rate, start=None, decay=1e-4):
    y, weight = torch.from_numpy(y), torch.from_numpy(weight.astype(np.float32))
    groups = [{"params": [p for k, p in n.named_parameters() if (k == "w" or "go" in k) == heavy], "weight_decay": decay * heavy} for heavy in (True, False)]
    opt = torch.optim.AdamW([g for g in groups if g["params"]], rate)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, rate, total_steps=epochs * (len(y) // batch + 1), pct_start=0.1)
    for epoch in range(epochs):
        if epoch == start:
            n.start()
        for some in torch.randperm(len(y)).split(batch):
            loss = (cross_entropy(n(x(some)), y[some], reduction="none") * weight[some]).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
    return n


def pictures(rows):
    return torch.from_numpy((rows[..., None] >> np.arange(15, -1, -1) & 1).astype(np.float32)[:, None])


def main(path, part):
    d = Digits(path)
    fit_, choose_, test = sets(d)
    odd_fit, odd_test = odd(d)
    everyone = {name: np.concatenate([p[name] for p in (fit_, choose_) if name in p]) for name in fit_ | choose_}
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
            out[name] = r, np.concatenate([p for _, p in z])
        return out

    good, bent, bad = seen(test, (0.0,)), seen(test, (1.0,)), seen(odd_test, (0.0, 1.0))

    def tell(name, split):
        def sums(r):
            with torch.no_grad():
                out = [split(some) for some in np.array_split(r, len(r) // 20000 + 1)]
            s, none = (torch.cat([o[i] for o in out]).numpy() for i in (0, 1))
            return s.argmax(1), s.max(1) - none.max(1)
        first, mine = sums(rows[:own])
        others, theirs = sums(rows[own:])
        for part in (0.005, 0.01, 0.015, 0.02):
            at = np.argsort(mine)
            one = np.full(10, mine[at][np.searchsorted(np.cumsum(weight[:own][at]), part * total)])
            # a bar for each digit, where one more digit lost buys equally many others at all ten
            best = None
            for price in 1.3 ** np.arange(-4, 30):
                bars, lost = np.zeros(10), 0
                for k in range(10):
                    a, b = first == k, others == k
                    value = np.concatenate([mine[a], theirs[b]])
                    gain = np.concatenate([-weight[:own][a] * price, weight[own:][b]])
                    order = np.argsort(value)
                    run = np.concatenate([[0], np.cumsum(gain[order])])
                    i = run.argmax()
                    bars[k] = value[order][i] if i < len(order) else np.inf
                    lost += weight[:own][a][mine[a] < bars[k]].sum()
                if best is None or abs(lost / total - part) < best[0]:
                    best = abs(lost / total - part), bars, lost / total
            for kind, bar in (("one bar ", one), ("ten bars", best[1])):
                line = []
                for group in (good, bent):
                    out = []
                    for k, (r, p) in group.items():
                        named, up = sums(r)
                        up = up >= bar[named]
                        right = named == d.digit[p]
                        out.append(f"{k} {100 * (up & right).mean():.1f}-{100 * (~up).mean():.1f}-{100 * (up & ~right).mean():.1f}")
                    line.append(" ".join(out))
                caught = {}
                for k, (r, p) in bad.items():
                    named, up = sums(r)
                    caught[k] = 100 * (up < bar[named]).mean()
                mean = np.mean([v for k, v in caught.items() if k != "near letters"])
                print(f"RESULT {name}, {kind} at {part}, caught {mean:.1f}, " + " ".join(f"{k} {v:.0f}" for k, v in caught.items()) + f", as written {line[0]}, bent {line[1]}", flush=True)
        print(name, round(time.time() - begin), "s", flush=True)

    if part == "net":
        n = Net()
        train(n, lambda some: pictures(rows[some.numpy()]), y, weight, 5, 512, 3e-3)
        return tell("net", lambda r: n.split(pictures(r)))
    if part.startswith("fine") or part.startswith("dots"):
        kind, plan, epochs = part.split()
        many = fine if kind == "fine" else lambda r: np.stack([r >> 8, r & 255], -1).astype(np.uint8)
        mine = many(rows)

        def grid(v):
            v = np.unpackbits(v, -1).astype(np.float32)
            return torch.from_numpy(v.reshape(len(v), 14, 8, 8) if kind == "fine" else v.reshape(len(v), 1, 16, 16))
        torch.manual_seed(1)
        n = Stack(grid(mine[-100000:]), plan, 14 if kind == "fine" else 1, 8 if kind == "fine" else 16)
        print(plan, n.bits / 16, "words", round(time.time() - begin), "s", flush=True)
        train(n, lambda some: grid(mine[some.numpy()]), y, weight, int(epochs), 1024, 6e-3, int(epochs) // 3, 0.0)
        return tell(f"{kind} {plan} in {n.bits / 16:.0f} words", lambda r: n.split(grid(many(r))))
    least = Least(x, y, weight)
    if part.startswith("tiles"):
        for plan in part.split()[1:]:
            torch.manual_seed(1)
            small = torch.from_numpy(x)
            n = Tiles(small, plan)
            print(plan, n.bits / 16, "words", flush=True)
            train(n, lambda some: small[some].float(), y, weight, 40, 1024, 8e-3, 14, 0.0)
            tell(f"tiles {plan} in {n.bits / 16:.0f} words", lambda r: n.split(torch.from_numpy(zones(r).astype(np.float32))))
        return None
    if part.startswith("two"):
        for plan in part.split()[1:]:
            bits, count, hidden, shift = (int(v) for v in plan.split(","))
            choose.ROWS = count
            units = least.pick() if count < 56 else sorted(range(56), key=lambda u: (u % 4, u // 4))
            small = torch.from_numpy(picked(x, units))
            torch.manual_seed(1)
            n = Two(small, hidden, bits, shift, 4 if bits else 0)
            train(n, lambda some: small[some].float(), y, weight, 90, 2048, 1e-2, 30, 0.0)
            tell(f"two layers, {bits or 'free'} bits {count} rows {hidden} between, shift {shift}", lambda r: n.split(torch.from_numpy(picked(zones(r), units).astype(np.float32))))
        return None
    for plan in part.split():
        bits, count, more = (int(v) for v in plan.split(","))
        choose.ROWS = count
        units = least.pick() if count < 56 else sorted(range(56), key=lambda u: (u % 4, u // 4))
        small = torch.from_numpy(picked(x, units))
        torch.manual_seed(1)
        n = train(Sums(small.shape[1], more, bits), lambda some: small[some].float(), y, weight, 90, 2048, 8e-3, 22)
        tell(f"{bits or 'free'} bits {count} rows {more} more sums", lambda r: n.split(torch.from_numpy(picked(zones(r), units).astype(np.float32))))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
