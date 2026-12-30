#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""linux names codes of remotes from on and off times, then gives times for random codes of its own, over its driver rc-loopback

usage sudo modprobe rc-loopback && sudo python3 board/loopback.py test/remotes.json
"""

import fcntl
import glob
import json
import os
import random
import select
import struct
import sys

from checks import HEAR_MODE, REMOTES, SCANCODE, SCANCODES, SEND_MODE, remote, scancodes

PULSES, TIMES = 2, 4        # modes of linux/lirc.h, for times we write and for times we read


def allow(folder, kinds):
    """lets decoders of these remotes listen"""
    for word in ["none", *("+" + REMOTES[k] for k in kinds)]:
        with open(f"{folder}/protocols", "w") as f:
            f.write(word)


def opened(path, way, mode):
    fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    fcntl.ioctl(fd, way, struct.pack("I", mode))
    return fd


def heard(fd, wait=1):
    """on and off times from a first on up to a last one"""
    out = []
    while select.select([fd], [], [], wait)[0]:
        wait = 0.3
        for v, in struct.iter_unpack("=I", os.read(fd, 4 * 256)):
            if v >> 24 == 1 or v >> 24 == 0 and out:
                out.append(v & 0xFFFFFF)
    return out[:len(out) - 1 | 1] if out else out


def main(path):
    device, = glob.glob("/sys/class/rc/rc*/lirc*")
    folder, file = os.path.dirname(device), "/dev/" + os.path.basename(device)
    with open(path) as f:
        have = json.load(f)
    right, alone = 0, 0
    codes, times = opened(file, HEAR_MODE, SCANCODES), opened(file, SEND_MODE, PULSES)
    for one in have["sent"]:
        want, said = [(one["proto"], one["code"], one["toggle"])], []
        for kinds in [one["kind"]], REMOTES:
            allow(folder, kinds)
            scancodes(codes, 0.2)
            os.write(times, struct.pack(f"={len(one['times'])}I", *one["times"]))
            said.append(scancodes(codes, 1))
        right += said[0] == want
        alone += said[1] == want
        print(one["kind"], one["words"], "wanted", *want, "linux heard", *said[0], "with all four decoders", *said[1], flush=True)
    n = len(have["sent"])
    print(f"linux names {right} of {n} codes of our senders, and {alone} with all four decoders at once")
    rnd, have["heard"] = random.Random(12), []
    allow(folder, [])
    codes, times = opened(file, SEND_MODE, SCANCODES), opened(file, HEAR_MODE, TIMES)
    for kind in list(REMOTES) * 10:
        words, proto, code = remote(rnd, kind, 0)
        heard(times, 0.2)
        os.write(codes, struct.pack(SCANCODE, 0, 0, proto, 0, code))
        have["heard"].append(dict(kind=kind, words=words, times=heard(times)))
        print(kind, words, "from linux", *have["heard"][-1]["times"], flush=True)
    with open(path, "w") as f:
        json.dump(have, f)
    sys.exit(right < n)


if __name__ == "__main__":
    main(sys.argv[1])
