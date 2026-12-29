# SPDX-License-Identifier: Apache-2.0
"""all of test_cec again, with short pulses on its pulled up wires"""

import spikes

spikes.on(0, 1)

from test_cec import *
