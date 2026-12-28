"""fits ten straight sums with weights of 4 bits and a bar for no digit, all in whole numbers as in our chip"""

import numpy as np
import torch
from torch.nn.functional import cross_entropy

torch.set_num_threads(4)

TOP = 7  # weights go from -7 to 7


def through(new, old):
    """value of new, slope of old"""
    return old + (new - old).detach()


class Sums(torch.nn.Module):
    """weights are one learned step times whole numbers, a last sum is a bar without weights"""

    def __init__(self, n):
        super().__init__()
        self.w = torch.nn.Parameter(torch.randn(10, n) * 0.05)
        self.extra = torch.nn.Parameter(torch.zeros(11))
        self.step = torch.nn.Parameter(torch.tensor(0.05))
        self.on = False

    def start(self):
        """picks a step for weights as they are"""
        self.on = True
        w = self.w.detach()
        steps = [w.abs().max() * k / 80 / TOP for k in range(6, 81)]
        self.step.data = min(steps, key=lambda s: ((torch.clamp(torch.round(w / s), -TOP, TOP) * s - w) ** 2).sum())

    def whole(self):
        """same sums in whole numbers"""
        step = self.step.detach().abs()
        weights = torch.clamp(torch.round(self.w.detach() / step), -TOP, TOP)
        weights = torch.cat([weights, torch.zeros(1, weights.shape[1])])
        return {"weights": weights.numpy().astype(np.int32), "extra": torch.round(self.extra.detach() / step).numpy().astype(np.int32)}

    def forward(self, x):
        w = self.w
        if self.on:
            s = through(self.step, self.step * (w.numel() * TOP) ** -0.5).abs() + 1e-6
            v = torch.clamp(w / s, -TOP, TOP)
            w = through(torch.round(v), v) * s
        return torch.nn.functional.pad(x @ w.T, (0, 1)) + self.extra


def fit(x, y, weight, epochs=90, batch=2048, seed=1, rate=8e-3, decay=1e-4):
    """x holds counts, one row a drawing, and y is 10 for no digit"""
    torch.manual_seed(seed)
    x, y, weight = torch.from_numpy(x.astype(np.float32)), torch.from_numpy(y), torch.from_numpy(weight.astype(np.float32))
    net = Sums(x.shape[1])
    opt = torch.optim.AdamW([{"params": [net.w], "weight_decay": decay}, {"params": [net.extra, net.step], "weight_decay": 0.0}], rate)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, rate, total_steps=epochs * (len(x) // batch + 1), pct_start=0.1)
    for epoch in range(epochs):
        if epoch == epochs // 4:
            net.start()
        for some in torch.randperm(len(x)).split(batch):
            loss = (cross_entropy(net(x[some]), y[some], reduction="none") * weight[some]).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
    return net.whole()


def lift(m, x, weight, part):
    """moves our bar so far that this part of all digits in x counts as no digit"""
    s = x.astype(np.int32) @ m["weights"].T + m["extra"]
    over = s[:, :10].max(1) - s[:, 10]
    at = np.argsort(over)
    m["extra"][10] += over[at][np.searchsorted(np.cumsum(weight[at]), part * weight.sum())]


def named(m, x):
    """digit with most points, or 10 below our bar"""
    return (x.astype(np.int32) @ m["weights"].T + m["extra"]).argmax(1)
