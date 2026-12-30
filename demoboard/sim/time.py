# SPDX-License-Identifier: Apache-2.0
"""time of a simulated board, which only goes on while a script waits or moves a pin"""

import sys

_path = sys.path
sys.path = ()
try:
    from time import *  # noqa: F403
finally:
    sys.path = _path


def sleep_us(us):
    import machine
    machine.tell("run", int(us * 1000))


def sleep_ms(ms):
    sleep_us(ms * 1000)


def sleep(s):
    sleep_us(s * 1000000)


def ticks_us():
    import machine
    return int(machine.ask("time"))


def ticks_ms():
    return ticks_us() // 1000


def ticks_add(a, b):
    return a + b


def ticks_diff(a, b):
    return a - b
