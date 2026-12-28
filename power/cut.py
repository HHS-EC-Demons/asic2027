#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""copies a dump from its first moment on, so time starts at 0 and ends after a given number of ns

python3 power/cut.py load.vcd 200000 > cut.vcd
"""

import re
import sys


def main():
    file, last = sys.argv[1], float(sys.argv[2])
    ps = {"1ps": 1, "1ns": 1000, "10ps": 10, "100ps": 100}
    first = None
    head = []
    with open(file) as f:
        for line in f:
            head.append(line)
            if line.startswith("$enddefinitions"):
                break
        step = ps[re.search(r"\$timescale\s+(\d+)\s*(\w+)", "".join(head)).expand(r"\1\2")]
        sys.stdout.writelines(head)
        for line in f:
            if line[0] == "#":
                at = int(line[1:])
                first = at if first is None else first
                if (at - first) * step > last * 1000:
                    break
                line = f"#{at - first}\n"
            sys.stdout.write(line)
    print(f"#{int(last * 1000 / step)}")


if __name__ == "__main__":
    main()
