"""fits scores with weights of few bits, all sums stay whole numbers as in our chip"""

import numpy as np
import torch
from torch.nn.functional import cross_entropy

torch.set_num_threads(4)

SQUASH = {
    "4": lambda f: np.minimum(f, 15),
    "3s": lambda f: np.minimum(f, 7),
    "3h": lambda f: np.minimum((f + 1) >> 1, 7),
    "2s": lambda f: np.minimum(f, 3),
    "2m": lambda f: np.minimum((f + 1) >> 1, 3),
    "2h": lambda f: np.minimum((f + 2) >> 2, 3),
}


def through(new, old):
    """value of new, slope of old"""
    return old + (new - old).detach()


class Few(torch.nn.Module):
    """weights from -top to top times one learned step"""

    def __init__(self, a, b, top):
        super().__init__()
        self.top = top
        self.w = torch.nn.Parameter(torch.randn(b, a) * 0.05)
        self.step = torch.nn.Parameter(torch.tensor(0.05))
        self.on = False

    def start(self):
        self.on = True
        # best step for weights as they are
        w = self.w.detach()
        steps = [w.abs().max() * k / 60 / self.top for k in range(6, 61)]
        self.step.data = min(steps, key=lambda s: ((torch.clamp(torch.round(w / s), -self.top, self.top) * s - w) ** 2).sum())

    def whole(self):
        return torch.clamp(torch.round(self.w / self.step), -self.top, self.top)

    def forward(self):
        if not self.on:
            return self.w
        g = (self.w.numel() * self.top) ** -0.5
        s = through(self.step, self.step * g).abs() + 1e-6
        v = torch.clamp(self.w / s, -self.top, self.top)
        return through(torch.round(v), v) * s


class Net(torch.nn.Module):
    def __init__(self, n, hidden, top, top2=7, high=15):
        super().__init__()
        self.hidden, self.high = hidden, high
        if hidden:
            self.u = Few(n, hidden, top)
            self.a = torch.nn.Parameter(torch.zeros(hidden))
            self.scale = torch.nn.Parameter(torch.tensor(1.0))
            self.v = Few(hidden, 10, top2)
        else:
            self.v = Few(n, 10, top)
        self.b = torch.nn.Parameter(torch.zeros(10))

    def forward(self, f):
        if self.hidden:
            h = (f @ self.u().T + self.a) * self.scale
            c = torch.clamp(h, 0, self.high)
            f = through(torch.floor(c), c) if self.u.on else c
        return f @ self.v().T + self.b


def fit(x, y, w, hidden=0, top=7, top2=7, high=15, epochs=30, batch=2048, seed=1, lr=6e-3, decay=1e-4, keep=None):
    """x holds small whole numbers, one row a digit"""
    torch.manual_seed(seed)
    f, y, w = torch.from_numpy(x.astype(np.float32)), torch.from_numpy(y), torch.from_numpy(w.astype(np.float32))
    net = Net(x.shape[1], hidden, top, top2, high)
    if hidden:
        net.scale.data = torch.tensor(0.5)
    whole_from = epochs // 3
    opt = torch.optim.AdamW([{"params": [p for n, p in net.named_parameters() if n.endswith("w")], "weight_decay": decay},
                             {"params": [p for n, p in net.named_parameters() if not n.endswith("w")], "weight_decay": 0.0}], lr)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, lr, total_steps=epochs * (len(f) // batch + 1), pct_start=0.1)
    for epoch in range(epochs):
        if epoch == whole_from:
            for m in net.modules():
                if isinstance(m, Few):
                    m.start()
        for part in torch.randperm(len(f)).split(batch):
            loss = (cross_entropy(net(f[part]), y[part], reduction="none", label_smoothing=0.02) * w[part]).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
    return whole(net)


def whole(net):
    """same net in whole numbers, a dict of arrays"""
    out = {"v": net.v.whole().detach().numpy().astype(np.int32)}
    if not net.hidden:
        out["b"] = np.round((net.b / net.v.step).detach().numpy()).astype(np.int32)
        return out
    out["u"] = net.u.whole().detach().numpy().astype(np.int32)
    scale = float((net.scale * net.u.step.abs()).detach())  # of one unit of a whole sum
    out["shift"] = max(0, round(-np.log2(max(abs(scale), 1e-9))))
    out["scale"] = scale
    out["a"] = np.round((net.a / net.u.step.abs()).detach().numpy()).astype(np.int32)
    out["b"] = np.round((net.b / net.v.step.abs()).detach().numpy()).astype(np.int32)
    out["high"] = net.high
    return out


def scores(m, x):
    x = x.astype(np.int32)
    if "u" in m:
        s = x @ m["u"].T + m["a"]
        x = np.clip(np.floor(s * m["scale"]).astype(np.int32), 0, m["high"])
    return x @ m["v"].T + m["b"]
