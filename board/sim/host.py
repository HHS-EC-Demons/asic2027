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
import checks  # noqa: E402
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


def stub(where, name, text):
    """a tool of a raspberry pi which only writes down its words"""
    path = os.path.join(where, name)
    with open(path, "w") as f:
        f.write(f"#!/bin/sh\necho {name} \"$@\" >> {where}/words\n{text}\n")
    os.chmod(path, 0o755)


def words(where):
    with open(os.path.join(where, "words")) as f:
        got = f.read().splitlines()
    os.remove(f.name)
    return got


def two_pins(where):
    p = pi.Pi5("Raspberry Pi 5 Model B Rev 1.0")
    p.free()
    p.put(4, 1)
    p.mode(4, "out")
    p.mode(3, "out")
    p.mode(4, "alt")
    p.mode(17, "out")
    assert p.get() == 1 << 3 | 1 << 4
    got = [w.split(" ", 1)[1] for w in words(where)]
    assert got == ["set 4 ip pu", "set 3 ip pu", "set 4 op dh", "set 3 op dl", "lev 4", "lev 3"], got
    print("pins of a raspberry pi 5 are right")


def fake(fd, board, commit, seen):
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
                os.write(fd, bytes([0x20, 0x27, 1, board]) + bytes.fromhex("75300e40") + bytes.fromhex(commit))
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


def whole(pack, where, board, number, commit):
    """our one file build from its load to its table"""
    ours, theirs = os.openpty()
    tty.setraw(theirs)
    seen = []
    threading.Thread(target=fake, args=(ours, number, commit, seen), daemon=True).start()
    p = subprocess.run([sys.executable, pack, "--board", board, "--port", os.ttyname(theirs), "--only", "who"], cwd=where,
                       capture_output=True, text=True, timeout=60)
    print(p.stdout, p.stderr)
    logs = [n for n in os.listdir(where) if re.fullmatch(rf"bench_{board}_\d{{8}}_\d{{6}}\.log", n)]
    with open(os.path.join(where, logs[0])) as f:
        print(f.read())
    assert p.returncode == 0 and "1 passed" in p.stdout and seen.count(b"V") == 1
    return [re.sub(r"/\S+\.bit", "FILE", w) for w in words(where)]


def main():
    pack = os.path.abspath(sys.argv[1])
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout[:8]
    with tempfile.TemporaryDirectory() as where:
        headers(where)
        registers(where)
        os.environ["PATH"] = f"{where}:{os.environ['PATH']}"
        stub(where, "pinctrl", "test $1 != lev || echo 1")
        stub(where, "fuser", "exit 1")
        stub(where, "gpiodetect", "echo 'gpiochip0 [pinctrl-rp1] (54 lines)'")
        stub(where, "openFPGALoader", "echo 'ir: 1 isc_done 1 isc_ena 0 init 1 done 1'")
        with open(os.path.join(where, "sudo"), "w") as f:
            f.write("#!/bin/sh\nshift\nexec \"$@\"\n")
        os.chmod(f.name, 0o755)
        two_pins(where)
        assert all(len(v) == 2 for v in line.Usb().parts())
        for way in checks.swd_ways(18, 19):
            said = checks.openocd(*way, *checks.DAP, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            text = said.communicate(timeout=30)[0]
            assert "invalid" not in text and "wrong" not in text, text
            print(way[0], *[t for t in text.splitlines() if "Error" in t or "not found" in t], sep=", ")
        got = whole(pack, where, "arty", 1, commit)
        assert got == ["openFPGALoader -b arty FILE"], got
        got = whole(pack, where, "acorn", 3, commit)
        assert got == ["fuser /dev/ttyAMA0", "gpiodetect ", "openFPGALoader --cable libgpiod --pins 10:9:11:8 FILE",
                       *[f"pinctrl set {g} ip pd" for g in (8, 9, 10, 11)]], got
    print("both loaders gave right commands")


if __name__ == "__main__":
    main()
