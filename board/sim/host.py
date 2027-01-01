# SPDX-License-Identifier: Apache-2.0
"""runs our one file build against a fake bridge on a pseudo terminal, and compares its numbers with linux headers

usage host.py bench.pyz, and with pace behind this only how many hidden devices a minute our script alone plays here
a file for two of our chips has same code, so only its load gets tried
"""

import contextlib
import glob
import hashlib
import io
import json
import os
import platform
import queue
import random
import re
import shutil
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
import drivers  # noqa: E402
import line  # noqa: E402
import look  # noqa: E402
import lottery  # noqa: E402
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


def sudo(where):
    """our tools go before those of this computer, and sudo only runs a command"""
    os.environ["PATH"] = f"{where}:{os.environ['PATH']}"
    with open(os.path.join(where, "sudo"), "w") as f:
        f.write("#!/bin/sh\nshift\nexec \"$@\"\n")
    os.chmod(f.name, 0o755)


def words(where):
    """commands which our tools got since we last read these"""
    path = os.path.join(where, "words")
    if not os.path.exists(path):
        return []
    with open(path) as f:
        got = f.read().splitlines()
    os.remove(path)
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
    got = [w for w in words(where) if w != "dtoverlay -l"]
    assert got == [f"pinctrl {w}" for w in ("set 4 ip pu", "set 3 ip pu", "set 4 op dh", "set 3 op dl", "lev 4", "lev 3")], got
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
    begin, log, state = time.time(), types.SimpleNamespace(name=""), types.SimpleNamespace(pi=None, real=True, minutes=0.01)
    assert look.tool(["sleep", "60"], 0.3) == (None, b"no end within 0.3 s")
    log = type("Log", (), {"name": "", "__call__": lambda *words: None})()
    signal.signal(signal.SIGALRM, bench.late)
    row = bench.one(log, state, ("hangs", "never ends", False, False, 0.3, lambda r: look.tool(["sleep", "60"])), 1)
    assert row == ("hangs", "failed", "no end within its time limit"), row
    row = bench.one(log, state, ("next", "ends", False, False, 0.3, lambda r: "fine"), 1)
    assert row == ("next", "passed", "fine") and time.time() - begin < 5, row
    row = bench.one(log, state, ("lottery", "may take its minutes too", False, False, 0.1, lambda r: time.sleep(0.4) or "fine"), 1)
    assert row == ("lottery", "passed", "fine"), row
    print("a hanging command and a hanging check end in time")


# linux removes an i2c bus only once no program holds its file open, and a raspberry pi 5 has another name for w1-gpio
OVERLAY = """
test "$1" != -d || shift 2
case $1 in
-l) cat {0}/list 2> /dev/null || echo "No overlays loaded";;
-r) while ls -l /proc/[0-9]*/fd 2> /dev/null | grep -q {0}/bus; do sleep 0.1; done; rm {0}/list;;
*) (echo "Overlays (in load order):"; echo "0:  $1  $2 $3 $4" | sed "s/w1-gpio/&-pi5/") > {0}/list;;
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
        assert p.overlay("w1-gpio gpiopin=4")[0] == 0
        mine = pi.Pi5("Raspberry Pi 5").words
        assert mine == [w for w in p.words if w != "w1-gpio gpiopin=4"] and len(mine) == len(p.words) - 1, mine
        p.remove("w1-gpio gpiopin=4")
        assert not look.overlays(), "a next check would find pin 4 in use"
        p.back()
    finally:
        os.open = was
    got = [w for w in words(where) if w != "dtoverlay -l"]
    assert got[-5:] == ["dtoverlay -r 0", "dtoverlay w1-gpio gpiopin=4", *BACK], got
    print("an i2c bus is closed before its overlay goes")


def beside(where):
    """an image may keep overlays beside its kernel only, and then each command names this folder"""
    was = look.FOLDERS, look.BESIDE
    look.FOLDERS, look.BESIDE = (f"{where}/none",), where
    try:
        p = pi.Pi5("Raspberry Pi 5")
        assert p.overlay("dht11 gpiopin=4")[0] == 0 and look.overlays()
        p.remove("dht11 gpiopin=4")
        assert not look.overlays()
    finally:
        look.FOLDERS, look.BESIDE = was
    got = [w for w in words(where) if not w.endswith(" -l")]
    assert got == [f"dtoverlay -d {where} dht11 gpiopin=4", f"dtoverlay -d {where} -r 0"], got
    print("overlays are found beside a kernel too")


def stamp(age):
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() - age))


def computer(where, programs, links=(), holds=(), overlays=(), files=(), typed=(), journal=(), pages=(), came=()):
    """programs, ssh connections, open wires, overlays, changed files and logins as look.py finds these on a bench

    came has seconds from a start of this computer to each overlay, which else came just now
    """
    proc = os.path.join(where, "proc")
    for name in ("proc", "left", "dev", "overlays"):
        shutil.rmtree(os.path.join(where, name), ignore_errors=True)
        os.mkdir(os.path.join(where, name))
    with open(f"{proc}/uptime", "w") as f:
        f.write("200000.00 700000.00\n")
    with open(f"{proc}/cmdline", "w") as f:
        f.write("console=tty1 rootwait\n")
    for pid, (parent, name, said, age, *root) in programs.items():
        os.mkdir(f"{proc}/{pid}")
        start = round((200000 - age) * os.sysconf("SC_CLK_TCK"))
        text = {"stat": f"{pid} ({name}) S {parent} " + "0 " * 17 + f"{start} 0 0\n", "cmdline": said.replace(" ", "\0") + "\0",
                "cgroup": f"0::/{'system' if root else 'user'}.slice/x\n", "status": f"Name:\t{name}\nUid:\t{0 if root else 1000}\t0\n"}
        if name in ("sshd", "tmux: client"):        # both write one title over all of their words
            text["cmdline"] = said + "\0\0"
        for k, v in text.items():
            with open(f"{proc}/{pid}/{k}", "w") as f:
                f.write(v)
    ss = "".join(f"0 0 10.0.0.9:22 {who} users:((\"sshd\",pid={pid},fd=4),(\"sshd\",pid={pid - 1},fd=4))\n"
                 f"\t cubic rto:204 lastsnd:9 lastrcv:{round(1000 * age)} lastack:9\n" for pid, who, age in links)
    said = "".join(f"{time.time() - age:.6f} bench sshd[9]: {text} ssh2\n" for age, text in journal)
    last = "".join(f"pi       {tty}        {address}        {stamp(begin)} {f'- {stamp(end)}  (00:02)' if end else '  still logged in'}\n"
                   for tty, address, begin, end in pages)
    for name, text in (("ss", ss), ("fuser", " ".join(map(str, holds))), ("journalctl", said), ("last", last)):
        with open(os.path.join(where, name), "w") as f:
            f.write(f"#!/bin/sh\ncat << 'END'\n{text}\nEND\n" + f"exit {int(name == 'fuser' and not holds)}\n")
        os.chmod(f.name, 0o755)
    with open(os.path.join(where, "list"), "w") as f:
        f.write("".join(f"{i}:  {text}\n" for i, text in enumerate(overlays)) or "No overlays loaded\n")
    for i, text in enumerate(overlays):
        os.mkdir(f"{where}/overlays/{i}_{text.split()[0]}")
        if i < len(came):
            os.utime(f"{where}/overlays/{i}_{text.split()[0]}", (time.time() - 200000 + came[i],) * 2)
    for name, age in [*[(f"left/{name}", age) for name, age in files], *[(f"dev/{name}", age) for name, age in typed]]:
        os.makedirs(os.path.dirname(f"{where}/{name}"), exist_ok=True)
        with open(f"{where}/{name}", "w"):
            pass
        os.utime(f"{where}/{name}", (time.time() - age, time.time()))


# a word, addresses and ports of made up visitors, which must never show up in a public terminal or in our raw log
PRIVATE = re.compile(r"SECRET|\d\.\d+\.\d|\b(?:4999|500\d|7000)\b")


def visitors(where):
    """each way in which somebody else may be at work on a bench is found, and nothing of ours is taken for one"""
    me = os.getpid()
    alone = {1: (0, "systemd", "/sbin/init", 199999, "root"), 891: (1, "sshd", "sshd: /usr/sbin/sshd -D [listener] 0 of 10-100", 199000, "root"),
             5676: (891, "sshd", "sshd: pi [priv]", 60, "root"), 5677: (5676, "sshd", "sshd: pi@pts/0", 60),
             5678: (5677, "tmux: client", "tmux new-session -t default ; new-window", 60),
             1142: (1, "tmux: server", "tmux new-session -t default", 190000),
             1200: (1142, "sh", "sh -c cat help; tail -f /dev/null", 189999), 1201: (1200, "tail", "tail -f /dev/null", 189999),
             1300: (1142, "bash", "bash -l", 9000), 5742: (1142, "bash", "bash -l", 60),
             me: (5742, "python3", "python3 bench_acorn.pyz", 5), me + 1: (me, "sudo", "sudo -n ss", 0, "root")}
    here = [(5677, "10.0.0.1:5000", 1)]
    other = {**alone, 9396: (891, "sshd", "sshd: pi [priv]", 9000, "root"), 9397: (9396, "sshd", "sshd: pi@notty", 9000)}
    away = [*here, (9397, "20.0.0.2:7000", 7200)]
    script = {**other, 6165: (9397, "bash", "bash -s", 257), 6181: (6165, "bash", "bash SECRET.sh 20.0.0.2:7000", 254),
              6266: (6181, "sudo", "sudo /SECRET/python3 --password SECRET", 161, "root"),
              6269: (6266, "python3", "/SECRET/python3 --password SECRET", 160, "root")}
    page = {**alone, 7001: (891, "sshd", "sshd: pi@pts/3", 9000), 7002: (7001, "tmux: client", "tmux new-session -t default", 9000)}
    copy = {**alone, 7000: (891, "sshd", "sshd: pi [priv]", 5, "root"), 7001: (7000, "sshd", "sshd: pi@notty", 5),
            7002: (7001, "sftp-server", "/usr/lib/openssh/sftp-server", 5)}
    two = [*here, (7001, "10.0.0.1:5001", 0)]
    mine = "i2c-gpio bus=7 i2c_gpio_sda=4 i2c_gpio_scl=3"
    was = look.PROC, look.PLACES, look.NOTE, look.WIRES, look.DEV, look.OVERLAYS, look.WATCH
    look.PROC, look.PLACES, look.NOTE, look.WIRES = f"{where}/proc", (f"{where}/left",), f"{where}/note", ("/dev/null",)
    look.DEV, os.environ["SSH_CONNECTION"] = f"{where}/dev", "10.0.0.1 5000 10.0.0.9 22"
    look.OVERLAYS, look.WATCH = f"{where}/overlays", 0.2

    def told(want, now, *seen, **more):
        """want is what a first look tells, and now what one tells which counts only programs"""
        computer(where, *seen, **more)
        for past, right in ((True, want), (False, now)):
            found = look.others([mine], past)
            got, text = [short for short, _ in found], "\n".join(look.lines(found))
            assert got == right and not PRIVATE.search(text), (text, right)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            busy = look.main()
        last = out.getvalue().splitlines()[-1]
        assert last.startswith("look busy, ") if busy else last == "look free.", last
        assert not PRIVATE.search(out.getvalue()), out.getvalue()
        cases.append(want)

    cases = []
    told([], [], alone, here)
    told([], [], alone, here, overlays=[mine], files=[("bench_acorn.pyz", 0)])
    told([], [], other, away)
    # one which only sends a sign of life runs nothing, as on four boards of a public bench on december 29, 2026
    for who in ("20.0.0.2:7000", "10.0.0.1:7000"):
        told([], [], other, [*here, (9397, who, 12)])
    told([], [], alone, here, overlays=["fpgas-cam-lens", mine], came=[20])
    late = ["an overlay of somebody else is loaded"]
    told(late, late, alone, here, overlays=["SECRET", mine], came=[600])
    for n, (want, *seen) in enumerate([
            ("3 programs have run in another ssh login for 4 minutes", script, away),
            ("openFPGALoader has run in another ssh login for 9 s",
             {**other, 7000: (9397, "openFPGALoader", "openFPGALoader SECRET.bit", 9)}, away),
            ("dtoverlay has run here for 2 s", {**alone, 7000: (1, "dtoverlay", "dtoverlay -r SECRET", 2, "root")}, here),
            ("a program has run in another window for 2 minutes", {**alone, 7000: (1300, "vim", "vim SECRET", 120)}, here),
            ("a program has held a wire for 50 minutes", {**alone, 7000: (1, "python3", "python3 SECRET.py", 3000)}, here, [7000]),
            ("an overlay of somebody else is loaded", alone, here, (), [mine, "SECRET bus=22"])]):
        told([want], [want], *seen)
    told([], [], {**alone, 700: (1, "gpiod", "/usr/sbin/gpiod", 199000, "root")}, here, [700])
    for name in ("SECRET.dtbo", "SECRET/SECRET"):
        told([f"a file of somebody else changed in {where}/left 0 s ago"], [], alone, here, files=[(name, 0)])
    # words of a program stay hidden, its name, terminal and age do not
    computer(where, script, away)
    names = look.others([mine])[0][1]
    assert [re.sub(r"\d+ (s|minutes)$", "", v) for v in names] == [f"{v} on no terminal for " for v in ("bash", "sudo", "python3")], names
    # a shell in another login starts a script only while we look
    for pid in (6181, 6266, 6269):
        os.rename(f"{where}/proc/{pid}", f"{where}/dev/{pid}")
    look.WATCH = 5
    threading.Timer(0.3, os.rename, (f"{where}/dev/6181", f"{where}/proc/6181")).start()
    names = look.lines(look.others([mine]))
    assert names[0].startswith("a program has run in another ssh login for ") and len(names) == 2, names
    cases.append(names)
    look.WATCH = 0.2
    # a page which copies our file, and one which was left open
    told([], [], copy, two)
    told([], [], page, two, typed=[("pts/3", 7200)])
    told(["another ssh login was used 5 minutes ago"], [], page, two, typed=[("pts/3", 300)])
    # logins which have ended
    told(["another ssh login was here 7 minutes ago"], [], alone, here, journal=[
        (420, "Accepted password for SECRET from 20.0.0.2 port 7000"), (900, "Accepted password for pi from 10.0.0.1 port 4999"),
        (5, "Failed password for root from 20.0.0.3 port 9")])
    told(["another ssh login was here 4 minutes ago"], [], alone, here, pages=[
        ("pts/0", "10.0.0.1", 60, 0), ("pts/3", "10.0.0.1", 420, 240), ("pts/4", "0.0.0.0", 200, 100)])
    told([], [], alone, here, pages=[("pts/3", "10.0.0.1", 9000, 7200)])
    with open(look.NOTE, "w") as f:             # terminals of our own
        f.write(f"10.0.0.1 5001 10.0.0.9 22 {round(time.time() - 400)}\n")
    told([], [], page, two)
    told([], [], alone, here, pages=[("pts/3", "10.0.0.1", 420, 240)])
    look.PROC, look.PLACES, look.NOTE, look.WIRES, look.DEV, look.OVERLAYS, look.WATCH = was
    print(f"{len(cases)} benches with and without visitors are told apart")


def fake(fd, board, commit, seen, khz=30000, lose=(), sizes=None):
    """enough of bench.v for a first check, its chip gives a status and nothing else

    lose has numbers of bytes which get lost on their way back, and sizes gets how many came at once
    """
    have, gone, lose, came = b"", 0, sorted(lose), queue.SimpleQueue()

    def take():
        """a serial line takes bytes whether our bridge still talks or not"""
        try:
            while more := os.read(fd, 65536):
                came.put(more)
                if sizes is not None:
                    sizes.append(len(more))
        except OSError:
            pass
        came.put(b"")

    def get(n):
        nonlocal have
        while len(have) < n:
            more = came.get()
            if not more:
                raise OSError("this script has gone")
            have += more
        out, have = have[:n], have[n:]
        return out

    def give(data):
        nonlocal gone
        gone += len(data)
        while lose and lose[0] < gone:
            at = len(data) - (gone - lose.pop(0))
            data = data[:at] + data[at + 1:]
        while data:
            data = data[os.write(fd, data):]

    threading.Thread(target=take, daemon=True).start()
    tape = [0xFFFF, *(level << 12 | 40 for level in lottery.steps(16))]    # as if no pin had a delay of its own
    status = [0, 0, 0, 0xFF00, 0, 0x2027, len(tape)]
    while True:
        try:
            c = get(1)
            seen.append(c)
            if c == b"V":
                give(line.MAGIC + bytes([board]) + khz.to_bytes(2, "big") + b"\x0e\x40" + bytes.fromhex(commit))
            elif c == b"L":
                give(b"\xff" * 8)
            elif c in b"WI":
                get(2)
                give(c)
            elif c in b"XAG":
                give(c)
            elif c == b"P":
                get(3 * int.from_bytes(get(2), "big"))
                give(c)
            elif c == b"N":                 # its recorder saw nothing
                give(b"\0\0")
            elif c == b"D":
                give(bytes(4 * int.from_bytes(get(2), "big")) + c)
            elif c == b"T":
                time.sleep(int.from_bytes(get(2), "big") / 1000)
                give(c)
            elif c == b"S":
                frame = get(int.from_bytes(get(2), "big"))
                head, words = {0x80: (1, status), 0x30: (3, tape)}.get(frame[0], (0, []))
                told = bytes(head) + b"".join(b"\1" + w.to_bytes(2, "big") for w in words)
                give(told.ljust(len(frame), b"\0")[:len(frame)])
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
    with open(os.path.join(where, max(logs))) as f:
        print(f.read())
    # one hello at its start, and one before wires go back
    assert p.returncode == 0 and "1 passed" in p.stdout and seen.count(b"V") == 2 and seen[-1] == b"X", (p.returncode, seen[-9:])
    return [re.sub(r"/\S+\.bit", "FILE", w) for w in words(where)]


# our whole script beside a made up raspberry pi 5, whose files and programs lie in a folder
DRIVER = """
import os, runpy, sys
where, sys.argv = sys.argv[1], sys.argv[2:]
sys.path.insert(0, sys.argv[0])
import look, pi
pi.MODEL = where + "/model"
look.PROC, look.PLACES, look.NOTE, look.WIRES, look.AGAIN = where + "/proc", (where + "/left",), where + "/none", ("/dev/null",), 0.2
was, there = os.open, os.path.exists
os.open = lambda p, flags, *more, **most: was(where + "/bus" if p == "/dev/i2c-7" else p, flags, *more, **most)
os.path.exists = lambda p: p == "/dev/i2c-7" or there(p)
runpy.run_path(sys.argv[0], run_name="__main__")
"""
BACK = ["dtoverlay -r 0", "pinctrl set 4 ip pu", "pinctrl set 3 ip pu"]


def beside_pi(where, pack, commit, act, *more):
    """runs our script there, act(its process) is called once a first check has passed

    gives its code and text, all commands for this computer and a last one for our bridge
    """
    with open(f"{where}/model", "w") as f:
        f.write("Raspberry Pi 5 Model B Rev 1.0\0")
    ours, theirs = os.openpty()
    tty.setraw(theirs)
    seen = []
    threading.Thread(target=fake, args=(ours, 3, commit, seen), daemon=True).start()
    p = subprocess.Popen([sys.executable, "-u", "-c", DRIVER, where, pack, "--port", os.ttyname(theirs), "--only", "clock", *more],
                         cwd=where, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         env={**os.environ, "TMPDIR": f"{where}/left"})     # where a look searches for new files
    text = ""
    for row in p.stdout:
        text += row
        if row.startswith("who"):
            time.sleep(0.5)
            act(p)
    p.wait()
    time.sleep(2)           # a second process may still give wires back
    os.close(theirs)
    os.close(ours)
    return p.returncode, text, [w for w in words(where) if w != "dtoverlay -l"], seen[-1:]


def ends(where, pack, commit):
    """wires and an overlay go back whatever ends our script, and nothing is touched while somebody else is at work"""
    alone, i2c = {1: (0, "systemd", "/sbin/init", 199999, "root")}, "i2c-gpio bus=7 i2c_gpio_sda=4 i2c_gpio_scl=3"
    other = {**alone, 7000: (1, "openFPGALoader", "/SECRET/openFPGALoader SECRET.bit --ip 20.0.0.2", 9)}

    def come(_):
        computer(where, other, overlays=[i2c])
    # this made up board has no wires, so check wires fails in a whole run
    for act, code, end in ((lambda p: None, 1, "2 passed, 1 failed"),
                           (lambda p: p.send_signal(signal.SIGTERM), 1, "stopped by SIGTERM"),
                           (lambda p: p.send_signal(signal.SIGHUP), 1, "stopped by SIGHUP"),
                           (lambda p: p.send_signal(signal.SIGINT), 1, "stopped by SIGINT"),
                           (lambda p: p.kill(), -signal.SIGKILL, "who")):
        computer(where, alone)
        os.remove(f"{where}/list")
        load = code != -signal.SIGKILL and end.endswith("failed")       # one run loads its board, others find this one loaded
        got, text, did, last = beside_pi(where, pack, commit, act, *["--loaded"] * (not load))
        assert got == code and end in text and did[-3:] == BACK and last == [b"X"], (got, text, did, last)
        assert any(w.startswith("openFPGALoader") for w in did) == load, did
        assert not os.path.exists(f"{where}/list"), "our overlay is still loaded"
    computer(where, alone)
    got, text, did, _ = beside_pi(where, pack, commit, come, "--loaded")
    assert got == 1 and "stopped, openFPGALoader has run here" in text and "2 passed, 1 failed" in text and did[-3:] == BACK, text
    computer(where, other)
    got, more, did, last = beside_pi(where, pack, commit, None)
    assert got == 1 and "stopped, openFPGALoader has run here" in more and not did and not last, (more, did, last)
    for name in glob.glob(f"{where}/bench_*.log"):
        with open(name) as f:
            more += f.read()
    assert "look busy, openFPGALoader" in more and not re.search(r"SECRET|20\.0\.0", text + more), text + more
    print("wires go back after an end, 4 signals and a visitor, and no wire moves while somebody else is here")


def pace(pack, where, commit, minutes):
    """how fast our script alone plays hidden devices, on a line which takes no time and loses three bytes

    this made up chip never says a word, so only devices without a name have equal answers
    """
    ours, theirs = os.openpty()
    tty.setraw(theirs)
    lose, sizes = [100000, 100001, 300000], []
    threading.Thread(target=fake, args=(ours, 3, commit, [], 60000, lose, sizes), daemon=True).start()
    p = subprocess.run([sys.executable, pack, "--board", "acorn", "--port", os.ttyname(theirs), "--only", "lottery", "--loaded",
                        "--share", "--minutes", str(minutes), "--log", f"{where}/pace.log"], cwd=where, capture_output=True, text=True,
                       timeout=60 * minutes + 120)
    with open(f"{where}/pace.log") as f:
        log = f.read()
    last = re.search(r"lottery +failed +([\d,]+) of ([\d,]+) answers equal, 0 right, ([\d,]+) without a name, 0 wrong, (\S+) a minute", p.stdout)
    assert last and last[2] == last[3] and p.returncode == 1, (p.stdout[-2000:], p.stderr[-2000:], log[-2000:])
    assert f"lottery.csv sha256 {hashlib.sha256(checks.asset('lottery.csv')).hexdigest()}" in log, log[:2000]
    rows = re.findall(r"\[lottery\] (\w+) (\d+) (rest|mid traffic) (\w+) \w+ no name none 0 e3b0c4 (equal|different) ", log)
    assert len(rows) == len(set(rows)) == int(last[2].replace(",", "")) and "lost bytes 2 times" in log, len(rows)
    assert "not played" not in log, "this computer makes other levels than our simulation"
    assert sum(row[4] == "equal" for row in rows) == int(last[1].replace(",", "")) > 0, last[0]
    waves = [w for turn in lottery.turns(lottery.rows(checks.asset("lottery.csv").decode()), random.Random(1))[:4] for w in turn]
    begin, n = time.process_time(), sum(len(lottery.made(some)) for some in waves)
    took = (time.process_time() - begin) / n
    print(f"python {platform.python_version()} on {os.cpu_count()} cores of {platform.machine()} made equal levels for {last[2]} hidden devices, "
          f"{last[4]} a minute with a line which takes no time, one core makes levels of one in {1000 * took:.1f} ms")
    print(f"a serial line at 1 Mbaud takes {sum(sizes) / 6e6:.2f} minutes for all {sum(sizes):,} bytes to our bridge, "
          f"{len(rows) / sum(sizes) * 6e6:,.0f} devices a minute, and answers come back meanwhile")


def acorn(pack, where, board, number, commit):
    """an acorn gets its bitstream over four wires of a raspberry pi 5, which go back afterwards"""
    got = whole(pack, where, board, number, commit)
    assert got == ["fuser -s /dev/ttyAMA0", "gpiodetect", "openFPGALoader --cable libgpiod --pins 10:9:11:8 FILE",
                   *[f"pinctrl set {g} ip pd" for g in (8, 9, 10, 11)]], got


def main():
    pack = os.path.abspath(sys.argv[1])
    with zipfile.ZipFile(pack) as z:
        about = json.loads(z.read("build.json"))
    commit = about["commit"]
    if sys.argv[2:] == ["pace"]:
        with tempfile.TemporaryDirectory() as where:
            return pace(pack, where, commit, 6)
    if about["board"] == "pair":
        with tempfile.TemporaryDirectory() as where:
            sudo(where)
            stub(where, "fuser", "exit 1")
            stub(where, "pinctrl", "test $1 != lev || echo 1")
            stub(where, "gpiodetect", "echo 'gpiochip0 [pinctrl-rp1] (54 lines)'")
            stub(where, "openFPGALoader", "echo 'ir: 1 isc_done 1 isc_ena 0 init 1 done 1'")
            acorn(pack, where, "pair", 4, commit)
        return print("our loader gave right commands")
    with tempfile.TemporaryDirectory() as where:
        headers(where)
        registers(where)
        limits()
        sudo(where)
        stub(where, "dtoverlay", OVERLAY.replace("{0}", where))
        stub(where, "pinctrl", "test $1 != lev || echo 1")
        visitors(where)
        words(where)
        one_bus(where)
        beside(where)
        two_pins(where)
        drivers.play()
        stub(where, "gpiodetect", "echo 'gpiochip0 [pinctrl-rp1] (54 lines)'")
        stub(where, "openFPGALoader", "echo 'ir: 1 isc_done 1 isc_ena 0 init 1 done 1'")
        ends(where, pack, commit)
        pace(pack, where, commit, 0.2)
        stub(where, "fuser", "exit 1")
        edges(where)
        words(where)
        assert all(len(v) == 2 for v in line.Usb().parts())
        for way in checks.swd_ways(0, *pi.Pi.swd, pi.Pi.drivers):
            text = look.tool(checks.openocd(*way, *checks.DAP), 30)[1].decode()
            assert "invalid" not in text and "wrong" not in text, text
            print(way[0], *[t for t in text.splitlines() if "Error" in t or "not found" in t], sep=", ")
        got = whole(pack, where, "arty", 1, commit)
        assert got == ["openFPGALoader -b arty FILE"], got
        acorn(pack, where, "acorn", 3, commit)
    print("both loaders gave right commands")


if __name__ == "__main__":
    main()
