"""picks rows of zones which name digits best together"""

import numpy as np

ROWS = 36  # as many as our data memory has room for


def flat(x):
    return np.concatenate([x.reshape(len(x), -1).astype(np.float32) / 4, np.ones((len(x), 1), np.float32)], 1)


class Least:
    """least squares over any part of all counts"""

    def __init__(self, x, y, weight):
        self.units = x.shape[1] * 4
        size = self.units * 4 + 1
        self.gram, self.right = np.zeros((size, size)), np.zeros((size, 11))
        for at in range(0, len(x), 50000):
            some = slice(at, at + 50000)
            f, v = flat(x[some]), weight[some, None].astype(np.float32)
            self.gram += f.T @ (f * v)
            self.right += f.T @ (np.eye(11, dtype=np.float32)[y[some]] * v)

    def good(self, units):
        """how much of all answers these rows explain"""
        at = np.array([u * 4 + i for u in units for i in range(4)] + [self.units * 4])
        return float((np.linalg.solve(self.gram[np.ix_(at, at)] + np.eye(len(at)) * 20, self.right[at]) * self.right[at]).sum())

    def pick(self):
        """adds best rows one by one, then swaps while that helps"""
        def add(units):
            return units + [max((u for u in range(self.units) if u not in units), key=lambda u: self.good(units + [u]))]

        units = []
        while len(units) < ROWS:
            units = add(units)
        now = self.good(units)
        while True:
            least = max(units, key=lambda u: self.good([v for v in units if v != u]))
            new = add([v for v in units if v != least])
            score = self.good(new)
            if score <= now * (1 + 1e-7):
                return sorted(units, key=lambda u: (u % 4, u // 4))
            units, now = new, score
