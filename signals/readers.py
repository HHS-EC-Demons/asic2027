# SPDX-License-Identifier: Apache-2.0
"""how a host reads answers of a naming program, one class for each program"""

import dataclasses


@dataclasses.dataclass
class Answer:
    kind: str
    wires: dict                 # pad of each role
    rate: int = 0
    turned: bool = False        # an inverted uart, or an spi which samples on a fall


def others(a):
    return [b for b in range(4) if b != a]


class Identify:
    """programs/identify.s knows uart, spi and i2c"""

    program = "programs/identify.s"
    frames = []                 # sent before a start, command byte first
    rates = {"uart": [921600, 460800, 230400, 115200, 57600, 38400, 19200, 9600]}
    kinds = ["uart", "spi", "i2c"]

    @staticmethod
    def read(words):
        """an answer, or none yet, and words of traffic after it"""
        if len(words) < 2:
            return None, []
        rnd, guess, *traffic = words
        if rnd == 0:
            scl = guess // 3
            return Answer("i2c", {"scl": scl, "sda": others(scl)[guess % 3]}), traffic
        if rnd < 5:
            cs, i = guess // 3, guess % 3
            clk, data = others(cs)[(i + 1) % 3], others(cs)[(i + (0 if rnd < 3 else 2)) % 3]
            return Answer("spi", {"cs": cs, "clk": clk, "data": data}, turned=not rnd % 2), traffic
        if rnd < 11:
            rate = Identify.rates["uart"][(rnd - 5) % 3 * 3 + (guess >> 2)]
            return Answer("uart", {"data": guess & 3}, rate, rnd >= 8), traffic
        return Answer(f"round {rnd}", {}), traffic


READERS = {"identify": Identify}
