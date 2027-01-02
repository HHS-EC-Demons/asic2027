# SPDX-License-Identifier: Apache-2.0
"""one file with script, programs and bitstream, so a board needs nothing else

usage pack.py board bitstream khz out.pyz
"""

import hashlib
import json
import os
import subprocess
import sys
import zipfile

import checks
import ears
import lottery

HERE = os.path.dirname(os.path.abspath(__file__))


def fill(out, bit, waves, build):
    """one file which python3 runs, build is all we know about its bitstream"""
    with open(out, "wb") as f:
        f.write(b"#!/usr/bin/env python3\n")
        with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            z.write(os.path.join(HERE, "bench.py"), "__main__.py")
            for name in ("checks.py", "draw.py", "line.py", "look.py", "pi.py", "lottery.py", "pair.py", "frames.py", "ears.py", "tight.py"):
                z.write(os.path.join(HERE, name), name)
            for name in ("cases.py", "readers.py", "traffic.py"):
                z.write(os.path.join(HERE, "..", "signals", name), name)
            for name in ("asm.py", "describe.py", "lines.py", "sheet.py"):
                z.write(os.path.join(HERE, "..", "tools", name), name)
            for name in checks.PROGRAMS:
                z.write(os.path.join(HERE, "..", "programs", f"{name}.s"), f"programs/{name}.s")
            if build["board"] == "pair":        # with two chips a bitstream has more bytes, so signals for one stay out
                z.write(os.path.join(HERE, "pair.csv"), "pair.csv")
                z.write(os.path.join(HERE, "..", "invented", "draw.py"), "invented/draw.py")
            else:
                for name in ears.FILES:
                    if not name.startswith("tools/"):       # these lie at its top already
                        z.write(os.path.join(HERE, "..", name), name)
                for name in ("window.s", "tight.csv"):
                    z.write(os.path.join(HERE, name), name)
                z.writestr("lottery.csv", lottery.turned(checks.asset("lottery.csv")))
                z.writestr("waves.json", waves)
            z.writestr("board.bit", bit, zipfile.ZIP_LZMA if build["board"] == "pair" else None)     # a third smaller, but slower
            z.writestr("build.json", json.dumps(build))
    os.chmod(out, 0o755)
    print(json.dumps(build), os.path.getsize(out), "bytes")


def main():
    board, bit, khz, out = sys.argv[1:]
    with open(bit, "rb") as f:
        data = f.read()
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, stdout=subprocess.PIPE, text=True,
                            check=True).stdout.strip()
    with open(os.path.join(HERE, "build", "waves.json"), "rb") as f:
        waves = f.read()
    fill(out, data, waves, {"board": board, "commit": commit[:8], "khz": int(khz), "sha256": hashlib.sha256(data).hexdigest(),
                            "run": os.environ.get("GITHUB_RUN_ID")})


if __name__ == "__main__":
    main()
