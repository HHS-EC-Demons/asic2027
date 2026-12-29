# SPDX-License-Identifier: Apache-2.0
"""all of test_ps2 again, with short pulses on its pulled up wires"""

import spikes

spikes.on(2, 3)

from test_ps2 import *
