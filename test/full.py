# SPDX-License-Identifier: Apache-2.0
"""writes core.v of a full chip, where each free slot takes its turn as if a program computed there without rest"""

import sys

TURN = "want[i] = elig[i] & ", "want[i] = (elig[i] | ~alive[i]) & "
EMPTY = "d_v <= (s_go & ~die[s_tid]) | ", "d_v <= (s_go & alive[s_tid] & ~die[s_tid]) | "

with open(sys.argv[1]) as f:
    text = f.read()
for old, new in TURN, EMPTY:
    assert text.count(old) == 1, f"{sys.argv[1]} holds {text.count(old)} times {old}"
    text = text.replace(old, new)
sys.stdout.write(text)
