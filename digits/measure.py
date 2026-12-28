"""counts digits and other drawings nobody fitted with which programs/number.s names right, measure.py digits.npz"""

import os
import sys

from chip import read
from draw import Digits, odd, sets
from fit import count

if __name__ == "__main__":
    d = Digits(sys.argv[1])
    count(read(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../programs/number.s")), d, sets(d)[2], odd(d)[1])
