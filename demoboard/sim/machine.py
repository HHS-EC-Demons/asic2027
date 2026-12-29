# SPDX-License-Identifier: Apache-2.0
"""stand-in for MicroPython's module machine, whose pins are those of world.cpp"""

_to = open("to_board", "w")
_back = open("from_board")
QUICK = 12              # our host port runs so many times faster than on a real board, near its limit


def tell(*what):
    _to.write(" ".join([str(w) for w in what]) + "\n")


def ask(*what):
    tell(*what)
    try:
        _to.flush()
    except OSError:                 # MicroPython has written all already and then fails to sync a pipe
        pass
    return _back.readline().strip()


class Bank:
    """registers for 48 pins, levels, drivers and pulls"""

    def __init__(self):
        self.out = self.oe = self.up = self.down = 0

    def set(self, **new):
        old = self.out, self.oe, self.up, self.down
        for name, v in new.items():
            setattr(self, name, v)
        now = self.out, self.oe, self.up, self.down
        if now != old:
            tell("pins", *[f"{v:x}" for v in now])

    def bit(self, name, n, v):
        return getattr(self, name) & ~(1 << n) | v << n


bank = Bank()


def levels():
    return int(ask("look"), 16)


class Memory:
    """registers of an RP2350 which Tiny Tapeout's library reads and writes for speed"""

    def place(self, at):
        """from 0xD0000010 on, a level or driver is written, set, cleared or turned, each for low and high pins"""
        i = (at - 0xD0000010) >> 2
        if not 0 <= i < 16:
            raise ValueError(f"no register {at:x} in this stand-in")
        return "out" if i < 8 else "oe", i >> 1 & 3, 32 * (i & 1)

    def __getitem__(self, at):
        if at in (0xD0000004, 0xD0000008):
            v, high = levels(), 32 * (at == 0xD0000008)
        else:
            name, _, high = self.place(at)
            v = getattr(bank, name)
        return v >> high & 0xFFFFFFFF

    def __setitem__(self, at, v):
        name, how, high = self.place(at)
        old, v, half = getattr(bank, name), v << high, 0xFFFFFFFF << high
        bank.set(**{name: [old & ~half | v, old | v, old & ~v, old ^ v][how] & (1 << 48) - 1})


mem32 = Memory()


class Pin:
    IN, OUT, OPEN_DRAIN, ALT = 0, 1, 2, 3
    PULL_UP, PULL_DOWN = 1, 2
    IRQ_FALLING, IRQ_RISING = 4, 8

    def __init__(self, id, mode=None, pull=None, value=None, alt=None):
        self.n = id.n if isinstance(id, Pin) else id
        if not 0 <= self.n < 48:
            raise ValueError("no such pin")
        if (mode, pull, value, alt) != (None,) * 4:
            self.init(mode, pull, value)

    def init(self, mode=None, pull=None, value=None, alt=None):
        """as in ports/rp2/machine_pin.c, where a pin without a pull in a call has none after it"""
        new = {"up": bank.bit("up", self.n, int(pull == self.PULL_UP)),
               "down": bank.bit("down", self.n, int(pull == self.PULL_DOWN))}
        if mode is not None:
            release(self.n)
            new["oe"] = bank.bit("oe", self.n, int(mode == self.OUT))
            if value is not None and mode == self.OUT:
                new["out"] = bank.bit("out", self.n, int(bool(value)))
        bank.set(**new)

    def value(self, v=None):
        if v is None:
            return levels() >> self.n & 1
        bank.set(out=bank.bit("out", self.n, int(bool(v))))

    def __call__(self, v=None):
        return self.value(v)

    def on(self):
        self.value(1)

    def off(self):
        self.value(0)

    high, low = on, off

    def toggle(self):
        self.value(not bank.out >> self.n & 1)

    def irq(self, handler=None, trigger=0, **_):
        return None


players = []


def release(n):
    """a pin which gets another use leaves its state machine"""
    for p in players:
        p.release(n)


_clock = 150000000


def freq(hz=None):
    global _clock
    if hz is None:
        return _clock
    if not 0 < hz <= 300000000 or hz % 1000000:
        raise ValueError("cannot change frequency")
    _clock = hz


class PWM:
    """only makes our chip's clock"""

    def __init__(self, pin, freq=None, duty_u16=None):
        self.n, self.hz = Pin(pin).n, 0
        if freq:
            self.freq(freq)

    def freq(self, hz=None):
        if hz is None:
            return self.hz
        self.hz = hz
        if self.n == 16:
            tell("clock", hz, _clock)

    def duty_u16(self, v=None):
        return 32768

    def deinit(self):
        if self.n == 16:
            tell("clock 0 0")
        self.hz = 0


class SoftSPI:
    MSB, LSB = 0, 1

    def __init__(self, baudrate=500000, *, polarity=0, phase=0, bits=8, firstbit=0, sck, mosi, miso):
        if polarity or phase or bits != 8 or firstbit:
            raise ValueError("this stand-in has mode 0 only")
        self.half, self.pins = baudrate * 2 * QUICK, (sck.n, mosi.n, miso.n)
        sck.init(Pin.OUT, value=0)
        mosi.init(Pin.OUT)
        miso.init(Pin.IN)

    def write_readinto(self, out, into):
        if len(out) != len(into):
            raise ValueError("buffers must be the same length")
        half = max(4, -(-_clock // 2 // self.half))
        into[:] = bytes.fromhex(ask("spi", half, *self.pins, bytes(out).hex()))


class Timer:
    PERIODIC, ONE_SHOT = 1, 0

    def init(self, **_):
        pass

    def deinit(self):
        pass


class ADC:
    CORE_TEMP = 4

    def __init__(self, pin):
        self.pin = pin
