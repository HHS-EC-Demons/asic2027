"""how well learned maps of strokes could do, conv.py digits.npz part parts"""

import sys
import time

import numpy as np
import torch
from torch.nn.functional import conv2d, cross_entropy

from draw import Digits
from net import through
from sweep import sets

torch.set_num_threads(4)


def pictures(rows):
    return ((rows[:, :, None] >> np.arange(15, -1, -1, dtype=np.uint16)) & 1).astype(np.float32)[:, None]


class Maps(torch.nn.Module):
    def __init__(self, k, size, hidden):
        super().__init__()
        self.size = size
        self.w = torch.nn.Parameter(torch.randn(k, 1, size, size) * 0.3)
        self.b = torch.nn.Parameter(torch.zeros(k))
        out = [torch.nn.Linear(k * 16, hidden), torch.nn.ReLU(), torch.nn.Linear(hidden, 10)] if hidden else [torch.nn.Linear(k * 16, 10)]
        self.out = torch.nn.Sequential(*out)

    def forward(self, x):
        a = conv2d(x, self.w, self.b, padding=self.size // 2)
        a = a / (self.w.flatten(1).norm(dim=1).view(1, -1, 1, 1) + 1e-6)
        on = through((a > 0).float(), torch.clamp(a * 0.5 + 0.5, 0, 1))
        return self.out(torch.nn.functional.avg_pool2d(on, 4).flatten(1) * 4)


def main(path, part, parts):
    d = Digits(path)
    fit, val = sets(d)
    rows, y, w = [], [], []
    for name, n, weight in (("mnist", 5, 1.0), ("pen", 30, 1.5), ("uji", 100, 1.5)):
        for k in range(n):
            rows.append(d.rows(fit[name], k + 1, 1.0 if k else 0.0))
            y.append(d.digit[fit[name]])
            w.append(np.full(len(fit[name]), weight, np.float32))
    rows, y, w = np.concatenate(rows), torch.from_numpy(np.concatenate(y)), torch.from_numpy(np.concatenate(w))
    tests = {f"{n}{' bent' if s else ''}": (torch.from_numpy(pictures(d.rows(p, 99, s))), d.digit[p]) for n, p in val.items() for s in (0, 1)}
    print(len(rows), list(tests), flush=True)
    plans = [(k, size, h) for k in (4, 6, 8, 12, 16) for size in (5, 3) for h in (0, 16)]
    for k, size, hidden in plans[part::parts]:
        t = time.time()
        torch.manual_seed(1)
        net = Maps(k, size, hidden)
        opt = torch.optim.AdamW(net.parameters(), 1e-2, weight_decay=1e-4)
        epochs = 15
        plan = torch.optim.lr_scheduler.OneCycleLR(opt, 1e-2, total_steps=epochs * (len(rows) // 1024 + 1), pct_start=0.15)
        for _ in range(epochs):
            for some in torch.randperm(len(rows)).split(1024):
                x = torch.from_numpy(pictures(rows[some.numpy()]))
                loss = (cross_entropy(net(x), y[some], reduction="none") * w[some]).mean()
                opt.zero_grad()
                loss.backward()
                opt.step()
                plan.step()
        with torch.no_grad():
            miss = [100 * np.mean(net(z).argmax(1).numpy() != v) for z, v in tests.values()]
        print(f"maps {k:2} size {size} hidden {hidden:2} miss", " ".join(f"{v:5.2f}" for v in miss), f"mean {np.mean(miss):.2f}  {time.time() - t:.0f} s", flush=True)
        f = net.w.detach().numpy()[:, 0]
        for a in f[:8]:
            a = a / np.abs(a).max()
            print("   ", " | ".join(" ".join(f"{v:4.1f}" for v in line) for line in a), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
