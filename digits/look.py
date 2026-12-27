"""tries which maps of strokes and gaps tell digits apart best"""

import sys
import time

import numpy as np
import torch
from numba import njit, prange

from draw import Digits, show

NAMES = ["ink"] + [f"{k}{n}" for k in "HVDE" for n in (3, 4, 5)] + ["T", "B", "L", "R", "TL", "TR", "BL", "BR", "T-", "B-", "L-", "R-"]
NAMES += ["gap" + "".join(c for c, b in zip("lrud", format(i, "04b")) if b == "1") for i in range(16)] + ["iUL", "iUR", "iDL", "iDR", "hole"]
M = len(NAMES)


@njit(cache=True)
def maps(r):
    m = np.zeros((M, 16), np.uint16)
    full = np.uint16(0xffff)

    def at(i):
        return r[i] if 0 <= i < 16 else np.uint16(0)

    up = np.zeros(17, np.uint16)
    down = np.zeros(17, np.uint16)
    for i in range(16):
        up[i + 1] = up[i] | r[i]
    for i in range(15, -1, -1):
        down[i] = down[i + 1] | r[i]
    for i in range(16):
        x = r[i]
        m[0, i] = x
        for n in (3, 4, 5):
            h = v = d = e = x
            for k in range(1, n):
                h &= np.uint16(x << k)
                v &= at(i + k)
                d &= np.uint16(at(i + k) << k)
                e &= np.uint16(at(i + k) >> k)
            m[1 + n - 3, i], m[4 + n - 3, i], m[7 + n - 3, i], m[10 + n - 3, i] = h, v, d, e
        a, b, l, q = at(i - 1), at(i + 1), np.uint16(x >> 1), np.uint16(x << 1)
        T, B, L, R = x & ~a, x & ~b, x & ~l, x & ~q
        m[13, i], m[14, i], m[15, i], m[16, i] = T, B, L, R
        m[17, i], m[18, i], m[19, i], m[20, i] = T & L, T & R, B & L, B & R
        m[21, i], m[22, i], m[23, i], m[24, i] = T & ~L & ~R, B & ~L & ~R, L & ~T & ~B, R & ~T & ~B
        il, ir = x, x
        for k in (1, 2, 4, 8):
            il |= np.uint16(il >> k)
            ir |= np.uint16(ir << k)
        for c in range(16):
            y = ~x & full
            y &= il if c & 8 else ~il & full
            y &= ir if c & 4 else ~ir & full
            y &= up[i] if c & 2 else ~up[i] & full
            y &= down[i + 1] if c & 1 else ~down[i + 1] & full
            m[25 + c, i] = y
        m[41, i], m[42, i], m[43, i], m[44, i] = ~x & a & l, ~x & a & q, ~x & b & l, ~x & b & q
    # everything a flood from outside reaches
    out = np.zeros(18, np.uint32)
    out[0] = out[17] = 0x3ffff
    room = np.full(18, 0x3ffff, np.uint32)
    for i in range(16):
        room[i + 1] = 0x20001 | (np.uint32(~r[i] & full) << 1)
    more = True
    while more:
        more = False
        for i in range(1, 17):
            y = out[i]
            z = (y | out[i - 1] | out[i + 1] | y << 1 | y >> 1 | 0x20001) & room[i]
            if z != y:
                out[i], more = z, True
    for i in range(16):
        m[45, i] = np.uint16(~r[i] & full) & ~np.uint16(out[i + 1] >> 1 & full)
    return m


@njit(cache=True, parallel=True)
def zones(rows):
    """dots of each map in 4 by 4 zones"""
    out = np.zeros((len(rows), M, 16), np.uint8)
    for n in prange(len(rows)):
        m = maps(rows[n])
        for k in range(M):
            for i in range(16):
                for c in range(16):
                    out[n, k, (i >> 2) * 4 + (c >> 2)] += m[k, i] >> (15 - c) & 1
    return out


def softmax(x, y, w, epochs=12, hidden=0, decay=1e-5):
    torch.manual_seed(1)
    x = torch.from_numpy(x.reshape(len(x), -1)).float()
    mean, std = x.mean(0), x.std(0) + 0.3
    y, w = torch.from_numpy(y), torch.from_numpy(w).float()
    layers = [torch.nn.Linear(x.shape[1], hidden), torch.nn.ReLU(), torch.nn.Linear(hidden, 10)] if hidden else [torch.nn.Linear(x.shape[1], 10)]
    net = torch.nn.Sequential(*layers)
    opt = torch.optim.AdamW(net.parameters(), 4e-3, weight_decay=decay)
    steps = epochs * (len(x) // 2048 + 1)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, 8e-3, total_steps=steps)
    for _ in range(epochs):
        for part in torch.randperm(len(x)).split(2048):
            loss = (torch.nn.functional.cross_entropy(net((x[part] - mean) / std), y[part], reduction="none") * w[part]).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
    return lambda z: net((torch.from_numpy(z.reshape(len(z), -1)).float() - mean) / std).argmax(1).numpy()


def main(path):
    d = Digits(path)
    for name in d.names:
        pick = d.of(name)
        for k in (0, 1):
            some = [pick[d.digit[pick] == v][k * 7 + 3] for v in range(10)]
            print(name, k)
            print(show(d.rows(some)))
            print("bent")
            print(show(d.rows(some, k, 1.0)))
    t = time.time()
    # what fits weights, and what only picks between them
    web = d.of("web")
    rest = {"mnist": d.of("mnist"), "pen": d.of("pen"), "uji": d.of("uji")[d.writer[d.of("uji")] < 40]}
    fit = {"mnist": rest["mnist"][:50000], "pen": rest["pen"][:6000], "uji": rest["uji"][d.writer[rest["uji"]] < 30]}
    val = {"mnist": rest["mnist"][50000:], "pen": rest["pen"][6000:], "uji": rest["uji"][d.writer[rest["uji"]] >= 30], "web": web[d.writer[web] % 2 == 0]}
    print({k: len(v) for k, v in fit.items()}, {k: len(v) for k, v in val.items()})
    xs, ys, ws = [], [], []
    for name, times, weight in (("mnist", 3, 1.0), ("pen", 16, 1.5), ("uji", 40, 1.5)):
        for k in range(times):
            xs.append(zones(d.rows(fit[name], k + 1, 1.0 if k else 0.0)))
            ys.append(d.digit[fit[name]])
            ws.append(np.full(len(fit[name]), weight))
    x, y, w = np.concatenate(xs), np.concatenate(ys), np.concatenate(ws)
    tests = {f"{n}{' bent' if s else ''}": (zones(d.rows(p, 99, s)), d.digit[p]) for n, p in val.items() for s in (0, 1)}
    print("made", x.shape, round(time.time() - t), "s", flush=True)

    # least squares, one map at a time
    flat = lambda z: np.concatenate([z.reshape(len(z), -1).astype(np.float32) / 4, np.ones((len(z), 1), np.float32)], 1)
    size = M * 16 + 1
    gram, right = np.zeros((size, size)), np.zeros((size, 10))
    for at in range(0, len(x), 50000):
        f, g = flat(x[at:at + 50000]), np.eye(10, dtype=np.float32)[y[at:at + 50000]]
        v = w[at:at + 50000, None].astype(np.float32)
        gram += f.T @ (f * v)
        right += f.T @ (g * v)
    seen = {n: (flat(z), v) for n, (z, v) in tests.items()}

    def score(some):
        at = np.concatenate([np.arange(k * 16, k * 16 + 16) for k in some] + [[size - 1]])
        c = np.linalg.solve(gram[np.ix_(at, at)] + np.eye(len(at)) * 20, right[at])
        miss = [np.mean((f[:, at] @ c).argmax(1) != v) for f, v in seen.values()]
        return np.mean(miss), miss

    some = []
    for _ in range(12):
        best = sorted((score(some + [k])[0], k) for k in range(M) if k not in some)
        some.append(best[0][1])
        print(len(some), NAMES[some[-1]], [f"{100 * v:.2f}" for v in score(some)[1]], "next", [(NAMES[k], round(100 * v, 2)) for v, k in best[1:5]], flush=True)
    print("tests", list(seen))
    for label, some_ in (("ink", [0]), ("all", list(range(M))), *((f"first {n}", some[:n]) for n in (4, 6, 8, 10, 12))):
        for hidden in (0, 16, 32):
            guess = softmax(x[:, some_], y, w, hidden=hidden)
            print(label, "hidden", hidden, [f"{100 * np.mean(guess(z[:, some_]) != v):.2f}" for z, v in tests.values()], round(time.time() - t), "s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
