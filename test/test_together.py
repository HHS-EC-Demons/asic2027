# SPDX-License-Identifier: Apache-2.0
"""one chip speaks eight protocols at once, each with an outside device which keeps its own time

These nine programs fill all 14 threads, all 19 wires, all 8 queues and all 4 nets.
"""

import random

import cocotb
from cocotb.triggers import Event, First, Timer

import i2c
import jtag
import leds
import ps2
import swd
import uart
from board import UI, UO, Board, Seat, now
from chip import fresh
from line import Line
from pulse import start_all, trace_uo

LEDS = 34
PROGRAMS = [
    ("uart_tx", {}, {}),
    ("uart_rx", {"ui0": "ui2"}, {}),
    ("spi_ctrl", {"uio0": "uo3", "uio1": "uo2", "uio2": "ui3", "uio3": "uo1", 0: 2, 1: 3}, {}),
    ("i2c_regs", {"uio2": "uio0", "uio3": "uio1"}, {}),
    ("ps2_device", {0: 4, 1: 5}, {"BOX": 70}),
    ("swd_target", {"uio2": "uio4", "uio3": "uio5"}, {"LO": 36, "HI": 52, "ACK": 68}),
    ("jtag_tap", {"uio0": "uio6", "uio1": "uio7", "uio2": "uo4", "uio3": "ui4", "net0": "net2"}, {"REG": 72}),
    ("ws2812_tx", {"uo0": "uo5", "net0": "net3", 0: 6, 1: 7}, {"FRAME": 76}),
    ("quadrature", {}, {"POS": 16, "MISSED": 17, "MOVE": 20}),
]


def share(c):
    """frames of several devices follow each other on one host port"""
    frame, free, busy = c.frame, Event(), []

    async def one(*a, **k):
        while busy:
            await free.wait()
        busy.append(1)
        try:
            return await frame(*a, **k)
        finally:
            busy.pop()
            free.set()
            free.clear()
    c.frame = one
