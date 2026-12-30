# SPDX-License-Identifier: Apache-2.0
"""runs our checks on a simulated board, start.py [check, MHz to sweep to, or stop at a first failure]"""

import sys

import machine

import first

what = sys.argv[1] if len(sys.argv) > 1 else None
try:
    if what and what.isdigit():
        ok = first.sweep(int(what))
        print("sweep gave", ok, "MHz")
    else:
        ok = first.main(stop=True) if what == "stop" else first.main(what)
except RuntimeError as e:
    print("stopped,", e)
    ok = False
machine.ask("end")
sys.exit(0 if ok else 1)
