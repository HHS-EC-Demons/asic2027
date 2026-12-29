# SPDX-License-Identifier: Apache-2.0
"""parts of sigrok's catalogue, each with traffic from its data sheet and what this traffic means

our chip plays both ends over its own pins in test_catalogue.py, and referee.py lets a decoder by other people
read these pins, which has to say what stands behind each line here
an spi line is "bytes sent / bytes answered", an i2c line is "w48 00 r48 19 80", all in hex, with t for a read
whose read bit is missing
"""

from typing import NamedTuple


class Spi(NamedTuple):
    lines: list                 # traffic, then what a decoder should say about it
    mode: int = 0
    on: str = ""                # options of its decoder
    said: str = "(.+)"          # which of its words count
    turned: bool = False        # select is high in a frame


class I2c(NamedTuple):
    lines: list
    on: str = ""
    said: str = "(.+)"
    khz: int = 400


def frame(text):
    """bytes sent and bytes answered, both of one length"""
    out, _, back = text.partition("/")
    out, back = bytes.fromhex(out), bytes.fromhex(back)
    n = max(len(out), len(back))
    return [*out.ljust(n, b"\0")], [*back.ljust(n, b"\0")]


def message(text):
    """parts of one message, each a direction, an address and its bytes"""
    parts = []
    for word in text.split():
        if len(word) == 3:
            parts.append((word[0], int(word[1:], 16), []))
        else:
            parts[-1][2].append(int(word, 16))
    return parts
