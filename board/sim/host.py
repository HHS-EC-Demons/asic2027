# SPDX-License-Identifier: Apache-2.0
"""runs our one file build against a fake bridge on a pseudo terminal, and compares its numbers with linux headers

usage host.py bench.pyz
"""

import os
import re
import subprocess
import sys
import tempfile
import threading
import tty

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import line  # noqa: E402
import pi  # noqa: E402

HEADERS = r"""
#include <asm/ioctls.h>
#include <asm/termbits.h>
#include <linux/i2c.h>
#include <linux/i2c-dev.h>
#include <linux/spi/spidev.h>
#include <stddef.h>
#include <stdio.h>
#define SHOW(x) printf("%lu ", (unsigned long)(x))
int main(void) {
    SHOW(TIOCGSERIAL); SHOW(TIOCSSERIAL); SHOW(TCGETS2); SHOW(TCSETS2); SHOW(BOTHER);
    SHOW(SPI_IOC_WR_MODE); SHOW(SPI_IOC_MESSAGE(1)); SHOW(I2C_RDWR);
    SHOW(sizeof(struct termios2)); SHOW(offsetof(struct termios2, c_ispeed));
    SHOW(sizeof(struct spi_ioc_transfer)); SHOW(offsetof(struct spi_ioc_transfer, speed_hz));
    SHOW(offsetof(struct spi_ioc_transfer, bits_per_word));
    SHOW(sizeof(struct i2c_msg)); SHOW(offsetof(struct i2c_msg, buf)); SHOW(sizeof(struct i2c_rdwr_ioctl_data));
    return 0;
}
"""


def headers(where):
    with open(os.path.join(where, "show.c"), "w") as f:
        f.write(HEADERS)
    with open(os.path.join(where, "watch.c"), "w") as f:
        f.write(pi.WATCH)
    subprocess.run(["gcc", "-o", f"{where}/show", f"{where}/show.c"], check=True)
    subprocess.run(["gcc", "-Wall", "-Werror", "-O2", "-o", f"{where}/watch", f"{where}/watch.c"], check=True)
    got = [int(v) for v in subprocess.run([f"{where}/show"], capture_output=True, text=True, check=True).stdout.split()]
    want = [line.TIOCGSERIAL, line.TIOCSSERIAL, line.TCGETS2, line.TCSETS2, line.BOTHER, pi.SPI_MODE, pi.SPI_FRAME,
            pi.I2C_MOVE, 44, 36, 32, 20, 26, pi.ctypes.sizeof(pi.Message), pi.Message.buf.offset,
            pi.ctypes.sizeof(pi.Messages)]
    assert got == want, f"headers say {got}, our script has {want}"
    print(f"{len(want)} numbers equal those of linux headers")


def registers(where):
    """pins of a raspberry pi on a file instead of its registers"""
    path = os.path.join(where, "gpiomem")
    with open(path, "wb") as f:
        f.write(bytes(4096))
    was, os.open = os.open, lambda p, flags: was(path if p == "/dev/gpiomem" else p, flags)
    try:
        for name, pulled in (("Raspberry Pi 3 Model B Rev 1.2", 38), ("Raspberry Pi 4 Model B Rev 1.4", 58)):
            p = pi.Pi(name)
            for i in range(64):
                p.reg[i] = 0
            p.mode(18, "out")
            p.mode(3, "alt")
            assert p.reg[1] == 1 << 24 and p.reg[0] == 4 << 9, "pin functions are wrong"
            p.mode(18, "in")
            assert p.reg[1] == 0
            p.put(18, 1)
            p.put(17, 0)
            assert p.reg[7] == 1 << 18 and p.reg[10] == 1 << 17, "levels are wrong"
            p.pull(18)
            assert p.reg[58] == (1 << 4 if pulled == 58 else 0)
            p.back()
    finally:
        os.open = was
    print("pin registers of raspberry pi 3 and 4 are right")


def fake(fd, commit, seen):
    """enough of bench.v for a first check, its chip gives a status and nothing else"""
    def get(n):
        out = b""
        while len(out) < n:
            out += os.read(fd, n - len(out))
        return out
    status = [0, 0, 0, 0xFF00, 0, 0x2027, 0]
    while True:
        try:
            c = get(1)
            seen.append(c)
            if c == b"V":
                os.write(fd, bytes.fromhex("202701017530") + bytes([14, 64]) + bytes.fromhex(commit))
            elif c == b"L":
                os.write(fd, b"\xff" * 8)
            elif c in b"WI":
                get(2)
                os.write(fd, c)
            elif c == b"X":
                os.write(fd, c)
            elif c == b"S":
                frame = get(int.from_bytes(get(2), "big"))
                words = b"".join(b"\1" + w.to_bytes(2, "big") for w in status)
                os.write(fd, ((b"\0" + words) if frame[0] == 0x80 else b"").ljust(len(frame), b"\0")[:len(frame)])
        except OSError:
            return


def main():
    pack = os.path.abspath(sys.argv[1])
    with tempfile.TemporaryDirectory() as where:
        headers(where)
        registers(where)
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout[:8]
        with open(os.path.join(where, "openFPGALoader"), "w") as f:
            f.write("#!/bin/sh\necho fake loader got \"$@\"\ntest \"$(head -c 2 \"$3\" | wc -c)\" = 2\n")
        os.chmod(f.name, 0o755)
        ours, theirs = os.openpty()
        tty.setraw(theirs)
        seen = []
        threading.Thread(target=fake, args=(ours, commit, seen), daemon=True).start()
        env = {**os.environ, "PATH": f"{where}:{os.environ['PATH']}"}
        p = subprocess.run([sys.executable, pack, "--port", os.ttyname(theirs), "--only", "who"], cwd=where, env=env,
                           capture_output=True, text=True, timeout=60)
        print(p.stdout, p.stderr)
        logs = [n for n in os.listdir(where) if re.fullmatch(r"bench_\d{8}_\d{6}\.log", n)]
        with open(os.path.join(where, logs[0])) as f:
            text = f.read()
        print(text)
        assert p.returncode == 0 and "1 passed" in p.stdout and "fake loader got -b arty" in text and seen.count(b"V") == 1


if __name__ == "__main__":
    main()
