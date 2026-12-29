# SPDX-License-Identifier: Apache-2.0
"""tells a first seed for made.py, a number as it is or one from a round of a public lottery

python3 signals/seed.py 10000
python3 signals/seed.py round35237512
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "invented"))
from run import value               # noqa: E402


def main():
    seed = sys.argv[1]
    print(f"first={int(value(seed)[:8], 16) if seed.startswith('round') else int(seed)}")


if __name__ == "__main__":
    main()
