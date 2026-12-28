# SPDX-License-Identifier: Apache-2.0
"""what recordings exist, how fast each one was sampled and what sigrok reads from each

python3 signals/survey.py dumps sigrok-test
"""

import os
import pathlib
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy

import records
import truth

NINE = "uart spi i2c usb_signalling jtag swd ps2 can".split()


def look(job):
    """rate, changes, shortest pulses in samples and lines sigrok says about one recording"""
    root, path, (name, wires, options) = job
    try:
        r = records.Record(pathlib.Path(root, path))
        raw = numpy.frombuffer(r.data(), dtype=f"<u{r.unit}")
    except Exception as e:
        return f"USED {path}|{name}|unreadable {type(e).__name__}"
    pulses, first, last, n = [], len(raw), 0, 0
    for wire, at in wires.items():
        bit = (raw >> at) & 1
        moved = numpy.flatnonzero(bit[1:] != bit[:-1]) + 1
        n += len(moved)
        if len(moved):
            first, last = min(first, moved[0]), max(last, moved[-1])
        gaps = numpy.sort(numpy.diff(moved))
        pulses.append(f"{wire}:{len(moved)}:" + ("/".join(str(gaps[int(len(gaps) * q)]) for q in (0, .01, .1, .5)) if len(gaps) else "-"))
    said = ""
    if r.rate:
        n = max(1, max(wires.values()) // 8 + 1)
        pathlib.Path(f"/tmp/{os.getpid()}.bin").write_bytes(raw.astype(f"<u{1 if n < 2 else 2 if n < 3 else 4}").tobytes())
        width = 8 if n < 2 else 16 if n < 3 else 32
        call = ":".join([name] + [f"{k}={v}" for k, v in {**wires, **options}.items()])
        out = subprocess.run(["sigrok-cli", "-i", f"/tmp/{os.getpid()}.bin", "-I",
                              f"binary:numchannels={width}:samplerate={int(r.rate)}", "-P", call],
                             capture_output=True, text=True, timeout=900)
        said = f"{len(out.stdout.splitlines())} lines {out.stderr.strip()[-90:]!r}"
    keep = " ".join(f"{k}={v}" for k, v in options.items())
    return (f"USED {path}|{name}|{r.rate and int(r.rate)}|{len(raw)}|{first}|{last}|{' '.join(pulses)}|{keep}|{said}")


if __name__ == "__main__":
    for name, r in records.everything(sys.argv[1]):
        if isinstance(r, Exception):
            print(f"HAVE {name}|unreadable|{type(r).__name__}")
        else:
            wires = " ".join(f"{k}={v.replace(' ', '_')}" for k, v in sorted(r.names.items()))
            print(f"HAVE {name}|{r.rate and int(r.rate)}|{r.samples()}|{r.unit}|{wires}")
    jobs = [(sys.argv[1], path, use) for path, uses in sorted(truth.listed(sys.argv[2]).items())
            for use in uses if use[0] in NINE]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        for line in pool.map(look, jobs):
            print(line, flush=True)
