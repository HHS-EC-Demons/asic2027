"""fits scores with weights of few bits, all sums stay whole numbers as in our chip"""

import numpy as np
import torch
from torch.nn.functional import cross_entropy, kl_div, log_softmax, softmax

torch.set_num_threads(4)

SQUASH = {
    "4": lambda f: np.minimum(f, 15),
    "3s": lambda f: np.minimum(f, 7),
    "3h": lambda f: np.minimum((f + 1) >> 1, 7),
    "2s": lambda f: np.minimum(f, 3),
    "2m": lambda f: np.minimum((f + 1) >> 1, 3),
}


def through(new, old):
    """value of new, slope of old"""
    return old + (new - old).detach()


class Few(torch.nn.Module):
    """weights are one learned step times whole numbers from -top to top, or only times odd ones"""

    def __init__(self, a, b, top, odd=False):
        super().__init__()
        self.top, self.odd = top, odd
        self.w = torch.nn.Parameter(torch.randn(b, a) * 0.05)
        self.step = torch.nn.Parameter(torch.tensor(0.05))
        self.on = False

    def near(self, v):
        return torch.clamp(2 * torch.floor(v / 2) + 1 if self.odd else torch.round(v), -self.top, self.top)

    def start(self):
        """picks a step for weights as they are"""
        self.on = True
        w = self.w.detach()
        steps = [w.abs().max() * k / 80 / self.top for k in range(6, 81)]
        self.step.data = min(steps, key=lambda s: ((self.near(w / s) * s - w) ** 2).sum())

    def whole(self):
        return self.near(self.w.detach() / self.step.detach().abs()).numpy().astype(np.int32)

    def forward(self):
        if not self.on:
            return self.w
        s = through(self.step, self.step * (self.w.numel() * self.top) ** -0.5).abs() + 1e-6
        v = torch.clamp(self.w / s, -self.top, self.top)
        return through(self.near(v), v) * s


class Net(torch.nn.Module):
    """dots of zones to 10 scores, straight or by way of some sums from 0 to high"""

    def __init__(self, n, hidden, first, last=(7, False), high=15):
        super().__init__()
        self.high = high
        self.u = Few(n, hidden, *first) if hidden else None
        self.a = torch.nn.Parameter(torch.zeros(hidden)) if hidden else None
        self.scale = torch.nn.Parameter(torch.tensor(0.5)) if hidden else None
        self.v = Few(hidden, 10, *last) if hidden else Few(n, 10, *first)
        self.b = torch.nn.Parameter(torch.zeros(10))

    def forward(self, f):
        if self.u:
            h = (f @ self.u().T + self.a) * self.scale
            c = torch.clamp(h, 0, self.high)
            f = through(torch.floor(c), c) if self.u.on else c
        return f @ self.v().T + self.b


def fit(x, y, w, hidden=0, first=(7, False), last=(7, False), high=15, epochs=30, batch=2048, seed=1, lr=6e-3, decay=1e-4, told=None):
    """x holds small whole numbers, one row a digit, told what a big net thinks of each"""
    torch.manual_seed(seed)
    f, y, w = torch.from_numpy(x.astype(np.float32)), torch.from_numpy(y), torch.from_numpy(w.astype(np.float32))
    told = None if told is None else torch.from_numpy(told.astype(np.float32))
    net = Net(x.shape[1], hidden, first, last, high)
    named = list(net.named_parameters())
    opt = torch.optim.AdamW([{"params": [p for n, p in named if n.endswith("w")], "weight_decay": decay},
                             {"params": [p for n, p in named if not n.endswith("w")], "weight_decay": 0.0}], lr)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, lr, total_steps=epochs * (len(f) // batch + 1), pct_start=0.1)
    for epoch in range(epochs):
        if epoch == epochs // 4:
            for m in net.modules():
                if isinstance(m, Few):
                    m.start()
        for some in torch.randperm(len(f)).split(batch):
            out = net(f[some])
            loss = cross_entropy(out, y[some], reduction="none", label_smoothing=0.02)
            if told is not None:
                loss = 0.3 * loss + 0.7 * 4 * kl_div(log_softmax(out / 2, 1), softmax(told[some] / 2, 1), reduction="none").sum(1)
            loss = (loss * w[some]).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
    return whole(net)


def whole(net):
    """same net in whole numbers"""
    if not net.u:
        return {"v": net.v.whole(), "b": np.round((net.b / net.v.step.abs()).detach().numpy()).astype(np.int32)}
    return {"u": net.u.whole(), "a": np.round((net.a / net.u.step.abs()).detach().numpy()).astype(np.int32),
            "scale": float((net.scale * net.u.step.abs()).detach()), "high": net.high,
            "v": net.v.whole(), "b": np.round((net.b / net.v.step.abs()).detach().numpy()).astype(np.int32)}


def scores(m, x):
    x = x.astype(np.int32)
    if "u" in m:
        x = np.clip(np.floor((x @ m["u"].T + m["a"]) * m["scale"]).astype(np.int32), 0, m["high"])
    return x @ m["v"].T + m["b"]
