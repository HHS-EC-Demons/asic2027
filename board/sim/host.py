# SPDX-License-Identifier: Apache-2.0
"""runs our one file build against a fake bridge on a pseudo terminal, and compares its numbers with linux headers

usage host.py bench.pyz
"""

import glob
import json
import os
import re
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import tty
import types
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bench  # noqa: E402
import checks  # noqa: E402
import line  # noqa: E402
import look  # noqa: E402
import pi  # noqa: E402

HEADERS = r"""
#include <asm/ioctls.h>
#include <asm/termbits.h>
#include <linux/gpio.h>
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
    SHOW(GPIO_GET_CHIPINFO_IOCTL); SHOW(GPIO_V2_GET_LINE_IOCTL); SHOW(sizeof(struct gpio_v2_line_request));
    SHOW(GPIO_V2_LINE_FLAG_INPUT | GPIO_V2_LINE_FLAG_EDGE_RISING | GPIO_V2_LINE_FLAG_EDGE_FALLING |
         GPIO_V2_LINE_FLAG_BIAS_PULL_UP);
    SHOW(offsetof(struct gpio_v2_line_request, num_lines)); SHOW(sizeof(struct gpio_v2_line_event));
    SHOW(GPIO_V2_LINE_EVENT_RISING_EDGE);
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
            pi.ctypes.sizeof(pi.Messages), pi.CHIP_INFO, pi.GET_LINES, struct.calcsize(pi.LINES), pi.BOTH_EDGES,
            struct.calcsize("=64I32sQI20s240s"), 48, 1]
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


def edges(where):
    """capture code of a raspberry pi 5 on a simulated gpio chip of this kernel"""
    at = "/sys/kernel/config/gpio-sim/bench"

    def root(text):
        return subprocess.run(["/usr/bin/sudo", "sh", "-c", text]).returncode == 0
    if not root(f"modprobe gpio-sim && mkdir -p {at}/bank/line3 && echo 28 > {at}/bank/num_lines && "
                f"echo pinctrl-rp1 > {at}/bank/label && echo 1 > {at}/live && sleep 1 && udevadm settle && "
                "chmod a+rw /dev/gpiochip*"):
        print("no gpio-sim in this kernel, so edges were not tried")
        return
    pull = glob.glob("/sys/devices/platform/gpio-sim.*/gpiochip*/sim_gpio3/pull")[0]
    root(f"chmod a+rw {pull}")
    p = pi.Pi5("Raspberry Pi 5 Model B Rev 1.0")
    p.get = lambda: 8

    def talk():
        for way in ("pull-down", *("pull-up", "pull-down") * 5):
            with open(pull, "w") as f:
                f.write(way)
            time.sleep(0.002)
    seen = p.watch(talk)
    assert [v for _, v in seen] == [8, *[0, 8] * 5, 0], seen
    gaps = [b - a for (a, _), (b, _) in zip(seen[1:], seen[2:])]
    assert all(0.0015 < g < 0.05 for g in gaps) and 0 <= seen[1][0] - seen[0][0] < 1, seen
    root(f"echo 0 > {at}/live")
    print("edges of a simulated gpio chip are right")


def limits():
    """a command and a check which hang become one failed line each, and a next check runs"""
    begin, log, state = time.time(), types.SimpleNamespace(name=""), types.SimpleNamespace(pi=None, real=True)
    assert look.tool(["sleep", "60"], 0.3) == (None, b"no end within 0.3 s")
    log = type("Log", (), {"name": "", "__call__": lambda *words: None})()
    signal.signal(signal.SIGALRM, bench.late)
    row = bench.one(log, state, ("hangs", "never ends", False, False, 0.3, lambda r: look.tool(["sleep", "60"])), 1)
    assert row == ("hangs", "failed", "no end within its time limit"), row
    row = bench.one(log, state, ("next", "ends", False, False, 0.3, lambda r: "fine"), 1)
    assert row == ("next", "passed", "fine") and time.time() - begin < 5, row
    print("a hanging command and a hanging check end in time")


# linux removes an i2c bus only once no program holds its file open
OVERLAY = """
case $1 in
-l) cat {0}/list 2> /dev/null || echo "No overlays loaded";;
-r) while ls -l /proc/[0-9]*/fd 2> /dev/null | grep -q {0}/bus; do sleep 0.1; done; rm {0}/list;;
*) (echo "Overlays (in load order):"; echo "0:  $1  $2 $3 $4") > {0}/list;;
esac"""


def one_bus(where):
    """an overlay goes although our script has used its bus, and one of another person stays"""
    with open(os.path.join(where, "bus"), "w"):
        pass
    was, os.open = os.open, lambda p, flags, *more, **most: was(f"{where}/bus" if p == "/dev/i2c-7" else p, flags, *more, **most)
    try:
        p = pi.Pi5("Raspberry Pi 5 Model B Rev 1.0")
        p.enable()
        p.file("/dev/i2c-7")
        assert look.overlays() == [(0, p.i2c_words)] and p.i2c_words in p.words, look.overlays()
        if os.path.exists("/proc/self/fd"):         # as on a real computer, this hangs while our script holds its bus open
            assert look.tool(["dtoverlay", "-r", "0"], 1)[0] is None
            words(where)
        begin = time.time()
        p.release()
        assert time.time() - begin < 5 and not look.overlays() and not p.files
        assert p.overlay("w1-gpio gpiopin=4")[0] == 0 and pi.Pi5("Raspberry Pi 5").words == ["dht11 gpiopin=4", p.i2c_words]
        p.back()
        assert not look.overlays()
    finally:
        os.open = was
    got = [w for w in words(where) if w != "dtoverlay -l"]
    assert got[-5:] == ["dtoverlay -r 0", "dtoverlay w1-gpio gpiopin=4", "pinctrl set 4 ip pu", "pinctrl set 3 ip pu"], got
    print("an i2c bus is closed before its overlay goes")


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
                os.write(fd, line.MAGIC + bytes([board]) + bytes.fromhex("75300e40") + bytes.fromhex(commit))
            elif c == b"L":
                os.write(fd, b"\xff" * 8)
            elif c in b"WI":
                get(2)
                os.write(fd, c)
            elif c in b"XA":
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
    with zipfile.ZipFile(pack) as z:
        commit = json.loads(z.read("build.json"))["commit"]
    with tempfile.TemporaryDirectory() as where:
        headers(where)
        registers(where)
        limits()
        os.environ["PATH"] = f"{where}:{os.environ['PATH']}"
        with open(os.path.join(where, "sudo"), "w") as f:
            f.write("#!/bin/sh\nshift\nexec \"$@\"\n")
        os.chmod(f.name, 0o755)
        stub(where, "dtoverlay", OVERLAY.replace("{0}", where))
        stub(where, "pinctrl", "test $1 != lev || echo 1")
        words(where)
        one_bus(where)
        two_pins(where)
        stub(where, "fuser", "exit 1")
        stub(where, "gpiodetect", "echo 'gpiochip0 [pinctrl-rp1] (54 lines)'")
        stub(where, "openFPGALoader", "echo 'ir: 1 isc_done 1 isc_ena 0 init 1 done 1'")
        edges(where)
        words(where)
        assert all(len(v) == 2 for v in line.Usb().parts())
        for way in checks.swd_ways(18, 19):
            text = look.tool(checks.openocd(*way, *checks.DAP), 30)[1].decode()
            assert "invalid" not in text and "wrong" not in text, text
            print(way[0], *[t for t in text.splitlines() if "Error" in t or "not found" in t], sep=", ")
        got = whole(pack, where, "arty", 1, commit)
        assert got == ["openFPGALoader -b arty FILE"], got
        got = whole(pack, where, "acorn", 3, commit)
        assert got == ["fuser /dev/ttyAMA0", "gpiodetect", "openFPGALoader --cable libgpiod --pins 10:9:11:8 FILE",
                       *[f"pinctrl set {g} ip pd" for g in (8, 9, 10, 11)]], got
    print("both loaders gave right commands")


if __name__ == "__main__":
    main()
