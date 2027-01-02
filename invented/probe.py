#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""writes probe.h, which tells what our first thread does on each clock, from names inside a build of our chip"""

import glob
import re
import sys

text = "".join(open(f).read() for f in glob.glob(f"{sys.argv[1]}/Vchip___024root.h"))
names = {}
for key, end in {"pc": r"slot__BRA__0__KET__\w*__DOT__pc", "ago": r"slot__BRA__0__KET__\w*__DOT__ago", "live": r"u_tape__DOT__live",
                 "tn": r"u_tape__DOT__tn", "lost": r"u_tape__DOT__lost"}.items():
    found = sorted(set(re.findall(rf"\b(\w*{end})\b", text)), key=len)
    print(key, found[:4])
    names[key] = found[0]
with open(f"{sys.argv[1]}/probe.h", "w") as f:
    f.write('#pragma once\n#include <cstdio>\n#include "Vchip___024root.h"\nstatic void probe(Vchip *t, long now) {\n'
            '  static const bool on = getenv("TRACE");\n  static int was = -1;\n  if (!on) return;\n  auto *r = t->rootp;\n'
            f'  int pc = r->{names["pc"]}, ago = int(r->{names["ago"]} << 15) >> 15;\n  if (pc == was) return;\n'
            f'  printf("pc %ld %d %d %d %d %d\\n", now, was = pc, ago, int(r->{names["live"]}), int(r->{names["tn"]}), int(r->{names["lost"]}));\n}}\n')
