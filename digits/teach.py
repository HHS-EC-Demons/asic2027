"""a big net whose doubts teach a small one more than labels alone, teach.py digits.npz big.pt"""

import sys
import time

import numpy as np
import torch
from torch.nn.functional import cross_entropy

from draw import Digits
from sweep import sets

torch.set_num_threads(4)


def pictures(rows):
    return torch.from_numpy(((rows[:, :, None] >> np.arange(15, -1, -1, dtype=np.uint16)) & 1).astype(np.float32)[:, None])


def big():
    def pair(a, b):
        return [torch.nn.Conv2d(a, b, 3, padding=1, bias=False), torch.nn.BatchNorm2d(b), torch.nn.ReLU()]

    return torch.nn.Sequential(*pair(1, 24), *pair(24, 24), torch.nn.MaxPool2d(2), *pair(24, 48), *pair(48, 48), torch.nn.MaxPool2d(2),
                               torch.nn.Flatten(), torch.nn.Dropout(0.3), torch.nn.Linear(768, 96), torch.nn.ReLU(), torch.nn.Linear(96, 10))


def answers(net, rows):
    net.eval()
    with torch.no_grad():
        return np.concatenate([net(pictures(rows[i:i + 4096])).numpy() for i in range(0, len(rows), 4096)])


def main(path, out):
    d = Digits(path)
    fit, val = sets(d)
    tests = {f"{n}{' bent' if s else ''}": (d.rows(p, 99, s), d.digit[p]) for n, p in val.items() for s in (0, 1)}
    torch.manual_seed(1)
    net = big()
    epochs, batch, times = 12, 512, {"mnist": 2, "pen": 10, "uji": 40}
    size = sum(len(fit[k]) * n for k, n in times.items())
    opt = torch.optim.AdamW(net.parameters(), 4e-3, weight_decay=1e-3)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, 4e-3, total_steps=epochs * (size // batch + 1), pct_start=0.2)
    for epoch in range(epochs):
        t = time.time()
        # new bends each time
        rows = np.concatenate([d.rows(fit[k], 1000 + epoch * 50 + i, 1.0 if i else 0.0) for k, n in times.items() for i in range(n)])
        y = torch.from_numpy(np.concatenate([d.digit[fit[k]] for k, n in times.items() for _ in range(n)]))
        net.train()
        for some in torch.randperm(len(rows)).split(batch):
            loss = cross_entropy(net(pictures(rows[some.numpy()])), y[some], label_smoothing=0.05)
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
        miss = [100 * np.mean(answers(net, r).argmax(1) != v) for r, v in tests.values()]
        print(epoch, " ".join(f"{v:5.2f}" for v in miss), f"mean {np.mean(miss):.2f}  {time.time() - t:.0f} s", flush=True)
    torch.save(net.state_dict(), out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
