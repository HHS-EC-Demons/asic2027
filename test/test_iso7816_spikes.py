# SPDX-License-Identifier: Apache-2.0
"""all of test_iso7816 again, with short pulses on its pulled up wire"""

import spikes

spikes.on(0)

from test_iso7816 import *
