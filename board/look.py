#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""tells if somebody else works on this computer, since all visitors of a public bench share one login

usage look.py, its last line begins with "look free" or "look busy"

terminals of such a bench are public, so nothing here shows an address, words or a file name of another visitor
"""

import datetime
import glob
import os
import re
import subprocess
import sys
import time

NEAR = 1800                         # seconds in which somebody who left may come back
AGAIN = 10                          # seconds until a second look, since a short command ends meanwhile
WATCH = 10                          # seconds in which a login which runs nothing may start a program
SOON = 120                          # seconds after a start in which a computer still sets itself up
NOTE = "/tmp/bench_ours"            # for each terminal of our own a line with its SSH_CONNECTION and seconds since 1970
OURS = "bench"                      # all files we leave have names which begin so
PROC, DEV, OVERLAYS = "/proc", "/dev", "/sys/kernel/config/device-tree/overlays"
PLACES = ("/tmp", "/var/tmp", "~")
FOLDERS = "/boot/firmware/overlays", "/boot/overlays", "/flash/overlays"     # where dtoverlay searches by itself
BESIDE = f"/lib/modules/{os.uname().release}/dtb/overlays"
WIRES = ("/dev/ttyAMA*", "/dev/ttyUSB*", "/dev/gpiochip*", "/dev/i2c-*", "/dev/spidev*")
TOOLS = {"openFPGALoader", "openocd", "dtoverlay", "dtparam", "flashrom"}
SHELLS = {"bash", "sh", "dash", "zsh"}
VIEWERS = {"sshd", "sshd-session", "login", "tmux", "tmux: client", "tmux: server", "less", "more", "cat", "tail", "sleep", "top",
           "man"}
COPIERS = {"sftp-server", "scp"}


def tool(words, limit=20, root=False, data=None, **more):
    """a command's code and output, with None as its code if it is missing or does not end in time"""
    words = [*(["sudo", "-n"] if root else []), *map(str, words)]
    more = {"stderr": subprocess.STDOUT, **more}
    try:
        p = subprocess.Popen(words, stdin=subprocess.DEVNULL if data is None else subprocess.PIPE,
                             stdout=subprocess.PIPE, **more)
    except FileNotFoundError:
        return None, b"no such command"
    try:
        out = p.communicate(data, limit)[0]
        return p.returncode, out
    except subprocess.TimeoutExpired:
        stop(p)
        return None, f"no end within {limit} s".encode()
    except BaseException:           # a signal, or time of a whole check ran out
        stop(p)
        raise


def stop(p):
    """ends a command, and leaves one alone which linux itself holds"""
    try:
        p.terminate()
    except PermissionError:         # it runs as root
        subprocess.Popen(["sudo", "-n", "kill", str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        p.wait(2)
    except subprocess.TimeoutExpired:
        pass


class Process:
    def __init__(self, pid, up):
        with open(f"{PROC}/{pid}/stat") as f:
            text = f.read()
        with open(f"{PROC}/{pid}/cmdline") as f:
            self.words = [w for w in f.read().split("\0") if w]
        with open(f"{PROC}/{pid}/cgroup") as f, open(f"{PROC}/{pid}/status") as s:
            self.person = "user.slice" in f.read() or int(re.search(r"^Uid:\s+(\d+)", s.read(), re.M)[1]) >= 1000
        first, last = text.index("("), text.rindex(")")
        rest = text[last + 2:].split()
        self.pid, self.name, self.parent = pid, text[first + 1:last], int(rest[1])
        self.age = max(0, up - int(rest[19]) / os.sysconf("SC_CLK_TCK"))
        # its other words may hold a password
        first, tty = (" ".join(self.words).split() or [self.name])[0], int(rest[4])
        self.text = f"{os.path.basename(first)} on {f'pts/{tty & 255}' if tty >> 8 == 136 else 'no terminal'} for {span(self.age)}"

    def calm(self):
        """a login, a viewer or a shell which runs no script"""
        return self.name in VIEWERS or self.name in SHELLS and all(w.startswith("-") for w in self.words[1:])


def uptime():
    with open(f"{PROC}/uptime") as f:
        return float(f.read().split()[0])


def everyone():
    """all programs by number, without those of linux itself"""
    out, up = {}, uptime()
    for name in os.listdir(PROC):
        if name.isdigit():
            try:
                p = Process(int(name), up)
            except (OSError, ValueError, TypeError):    # ended while we looked
                continue
            if p.words:
                out[p.pid] = p
    return out


def peer(address, port):
    return f"{re.sub(r'^::ffff:|%.*', '', address.strip('[]'))}:{port}"


def links():
    """for each process of an ssh connection, its peer and seconds since this peer sent something"""
    out = {}
    text = tool(["ss", "-Htnpi", "state", "established"], 5, root=True, stderr=subprocess.DEVNULL)[1]
    for part in re.split(r"\n(?=\S)", text.decode(errors="replace")):
        ends = re.findall(r"(\S+):(\d+)", part.split("users:")[0])
        heard = re.search(r"\blastrcv:(\d+)", part)
        if len(ends) > 1 and "sshd" in part:
            for pid in re.findall(r"pid=(\d+)", part):
                out[int(pid)] = peer(*ends[1]), int(heard[1]) / 1000 if heard else 0
    return out


def ours():
    """peers of terminals which belong to this visit, and when a note was made of each"""
    lines = [os.environ.get("SSH_CONNECTION", "")]
    try:
        with open(NOTE) as f:
            lines += f
    except OSError:
        pass
    lines = [line.split() for line in lines]
    return {peer(*w[:2]) for w in lines if len(w) > 3}, [int(w[4]) for w in lines if len(w) == 5]


def idle(tty, heard):
    """seconds since somebody typed in a terminal, or since a login without one sent something"""
    try:
        return max(0, time.time() - os.stat(f"{DEV}/{tty}").st_atime)
    except (OSError, ValueError):
        return heard or 0


def gone(peers, notes):
    """seconds since an ssh login of somebody else began or ended, for each one of a short while ago

    all pages of a bench reach it from one address, so of these only terminals count which a list of logins has
    """
    out, now, homes = [], time.time(), {p.rsplit(":", 1)[0] for p in peers}
    text = tool(["journalctl", "-q", "-o", "short-unix", "--no-pager", f"--since=-{NEAR}s", "-t", "sshd", "-t", "sshd-session"],
                10, root=True, stderr=subprocess.DEVNULL)[1].decode(errors="replace")
    for t, address, port in re.findall(
            r"^(\d+)\S* .*(?:Accepted \S+ for \S+ from|Disconnected from user \S+) (\S+) port (\d+)", text, re.M):
        if peer(address, port) not in peers and address not in homes:
            out.append(now - int(t))
    text = tool(["last", "-i", "-n", "100", "--time-format", "iso"], 10)[1].decode(errors="replace")
    for address, *times in re.findall(r"^\S+ +pts/\d+ +(\S+) +(\S+T\S+) +(?:- (\S+T\S+)|gone)", text, re.M):
        begin, end = [datetime.datetime.fromisoformat(t).timestamp() if t else 0 for t in times]
        if address != "0.0.0.0" and not any(0 <= at - begin < 120 for at in notes):
            out.append(now - max(begin, end))
    return sorted(t for t in out if t < NEAR)


def tree(name, *words, limit=20, root=True):
    """dtoverlay or dtparam, told of a folder beside its kernel if an image has overlays only there"""
    away = os.path.isdir(BESIDE) and not any(os.path.exists(f"{d}/README") for d in FOLDERS)
    return tool([name, *(["-d", BESIDE] if away else []), *words], limit, root)


def overlays():
    """number and words of each overlay which somebody loaded since this computer started

    a raspberry pi 5 takes w1-gpio-pi5 for w1-gpio, and this name ends without -pi5 here
    """
    for root in (False, True):
        code, text = tree("dtoverlay", "-l", limit=5, root=root)
        if code == 0:
            break
    text = re.sub(r"^(\d+:\s+\S+)-pi5(?=\s|$)", r"\1", text.decode(errors="replace"), flags=re.M)
    return [(int(n), " ".join(words.split())) for n, words in re.findall(r"^(\d+):\s+(.*)$", text, re.M)]


def early(number):
    """true if this overlay came with a start of this computer, as one for a camera of a public bench does"""
    for place in glob.glob(f"{OVERLAYS}/{number}_*"):
        try:
            return os.stat(place).st_mtime < time.time() - uptime() + SOON
        except OSError:             # gone meanwhile
            pass
    return False


def recent():
    """time of a newest file of somebody else, and one of our places which holds it"""
    best, begin, boot = None, time.monotonic(), time.time() - uptime() + SOON
    for place in map(os.path.expanduser, PLACES):
        for at, dirs, files in os.walk(place):
            top = at == place
            dirs[:] = [d for d in dirs if not d.startswith((".", OURS, "systemd-private", "tmux-"))]
            if time.monotonic() - begin > 5:
                return best
            for name in files:
                if top and name.startswith(".") or name.startswith(OURS):
                    continue
                try:
                    s = os.lstat(os.path.join(at, name))
                except OSError:
                    continue
                t = max(s.st_mtime, s.st_ctime)
                if t > boot and (best is None or t > best[0]):
                    best = t, place
    return best


def span(seconds):
    return f"{round(seconds)} s" if seconds < 90 else f"{round(seconds / 60)} minutes"


def others(overlay=(), past=True):
    """what somebody else does here, as pairs of a text and more lines about programs, nothing if we are alone

    overlay has words of our own ones, and without past only programs count which run now, and no older login or file
    """
    everybody, found, told, (peers, notes), me = everyone(), [], set(), ours(), os.getpid()

    def above(pid, now=everybody):
        while pid in now:
            yield pid
            pid = now[pid].parent

    up = set(above(me))
    family = up | {pid for pid in everybody if me in above(pid)}

    def add(did, programs, where):
        """one text for all programs of one place, and a line with name, terminal and age of each"""
        programs = sorted((p for p in programs if p.pid not in family and p.pid not in told), key=lambda p: -p.age)
        if programs:
            told.update(p.pid for p in programs)
            n = len(programs)
            what = ", ".join(sorted({p.name for p in programs} & TOOLS)) or ("a program" if n == 1 else f"{n} programs")
            found.append((f"{what} {'has' if n == 1 else 'have'} {did} {where} for {span(programs[0].age)}",
                          [p.text for p in programs]))

    # logins over ssh, each with all programs below
    heard, quiet = links(), []
    homes = {p.rsplit(":", 1)[0] for p in peers}
    for p in list(everybody.values()):
        title = re.fullmatch(r"sshd(?:-session)?: ([^\s@\[]+)(?:@(\S+))?", p.words[0].strip())
        if not title or p.pid in up:
            continue
        who, silent = heard.get(p.pid) or heard.get(p.parent) or (None, None)
        below = [q for q in everybody.values() if p.pid in above(q.pid) and q is not p]
        copies = title[2] in (None, "notty") and below and all(q.name in COPIERS for q in below)
        if who in peers or who and who.rsplit(":", 1)[0] in homes and copies:   # a page has one more login for our file
            continue
        busy, silent = [q for q in below if not q.calm()], idle(title[2] or "notty", silent)
        add("run", busy, "in another ssh login")
        if not busy and title[2] in (None, "notty"):
            quiet.append(p.pid)     # each board of a public bench has one which only sends a sign of life every 30 s
        elif past and not busy and silent < NEAR:
            found.append((f"another ssh login was used {span(silent)} ago", []))
    # other windows of a terminal which visitors share, whose first one shows a help text since this computer started
    for server in [p for p in everybody.values() if p.name == "tmux: server" or p.name == "tmux" and p.parent == 1]:
        add("run", [q for q in everybody.values() if server.pid in above(q.pid) and not q.calm() and q.age < server.age - 10],
            "in another window")
    add("run", [q for q in everybody.values() if q.name in TOOLS], "here")
    files = [f for pattern in WIRES for f in glob.glob(pattern)]
    if files:
        text = tool(["fuser", *files], 5, root=True, stderr=subprocess.DEVNULL)[1]
        held = [everybody[int(n)] for n in re.findall(rb"\d+", text) if int(n) in everybody]
        add("held", [q for q in held if q.person], "a wire")
    if any(words not in overlay and not early(n) for n, words in overlays()):
        found.append(("an overlay of somebody else is loaded", []))
    left = gone(peers, notes) if past and not found else []
    if left:
        found.append((f"another ssh login was here {span(left[0])} ago", []))
    newest = recent() if past else None
    if newest and time.time() - newest[0] < NEAR:
        found.append((f"a file of somebody else changed in {newest[1]} {span(time.time() - newest[0])} ago", []))
    end = time.monotonic() + WATCH
    while past and quiet and not found and time.monotonic() < end:      # it may work in steps
        time.sleep(0.1)
        now = everyone()
        below = [q for q in now.values() if any(pid in quiet for pid in above(q.pid, now))]
        add("run", [q for q in below if not q.calm()], "in another ssh login")
    return found


def lines(found):
    return [row for text, programs in found for row in (text, *[f"  {p}" for p in programs])]


def main():
    found = others()
    print("\n".join(lines(found)))
    print(f"look busy, {found[0][0]}." if found else "look free.")
    return int(bool(found))


if __name__ == "__main__":
    sys.exit(main())
