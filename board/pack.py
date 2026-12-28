# SPDX-License-Identifier: Apache-2.0
"""one file with script, programs and bitstream, so a board needs nothing else

usage pack.py arty.bit khz out.pyz
"""

import hashlib
import json
import os
import subprocess
import sys
import zipfile

import checks

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    bit, khz, out = sys.argv[1:]
    with open(bit, "rb") as f:
        data = f.read()
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, stdout=subprocess.PIPE, text=True,
                            check=True).stdout.strip()
    build = {"board": "arty a7 35t", "commit": commit[:8], "khz": int(khz), "sha256": hashlib.sha256(data).hexdigest(),
             "run": os.environ.get("GITHUB_RUN_ID")}
    with open(out, "wb") as f:
        f.write(b"#!/usr/bin/env python3\n")
        with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(os.path.join(HERE, "bench.py"), "__main__.py")
            for name in ("checks.py", "line.py", "pi.py"):
                z.write(os.path.join(HERE, name), name)
            z.write(os.path.join(HERE, "..", "tools", "asm.py"), "asm.py")
            for name in checks.PROGRAMS:
                z.write(os.path.join(HERE, "..", "programs", f"{name}.s"), f"programs/{name}.s")
            z.writestr("arty.bit", data)
            z.writestr("build.json", json.dumps(build))
    with open(os.path.join(os.path.dirname(out), "build.json"), "w") as f:
        json.dump(build, f)
    os.chmod(out, 0o755)
    print(json.dumps(build), os.path.getsize(out), "bytes")


if __name__ == "__main__":
    main()
