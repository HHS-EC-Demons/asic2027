# Public draws

Eight times a public lottery chose what our chip had to do, so nobody could pick easy cases. Our rules were on GitHub before each lottery number existed, and a first result stands even where a later version did better.

| Draw | Round | Rules on GitHub, UTC | Number drawn, UTC | Time between | First result |
|---|---|---|---|---|---|
| 1,000 protocols nobody planned | 35220987 | [December 28, 13:19:23](https://github.com/HHS-EC-Demons/asic2027/blob/65e3b0a932263d0dbbd6248eb6cec1aaeeec0610/docs/invented.md) | December 28, 13:58:45 | 39 min | 947 work, 50 stop at a limit of our compiler and 3 are wrong, [table](invented.md#result) |
| 8,640 hidden devices | 35237512 | [December 29, 02:45:29](https://github.com/HHS-EC-Demons/asic2027/blob/50f5882570f99af872570bf4cdc4387f3440cb08/docs/signals.md) | December 29, 03:45:00 | 59 min | 8,475 get a right name, 164 none and 1 a wrong one, [table](signals.md#larger-blind-test) |
| 1,000 protocols between two of our chips in one FPGA | 35269012 | [December 29, 20:47:14](https://github.com/HHS-EC-Demons/asic2027/blob/70eca88ed1d70d1cfd08adf83192d14e135b1a98/docs/board.md), and a hash of our last file [December 30, 01:49:09](https://github.com/HHS-EC-Demons/asic2027/blob/c882d44629f16c7dad347259cb2ca36276b9e122/docs/board.md) | December 30, 06:00:00 | 9 h 12 min and 4 h 10 min | 951 work, 49 stop and none is wrong, [table](board.md#result-of-two-chips-on-a-real-board) |
| 1,000 more protocols nobody planned | 35286112 | [December 30, 19:25:37](https://github.com/HHS-EC-Demons/asic2027/blob/a7b95a93040b7de39d44f9d254c63bbcc7733c01/docs/invented.md) | December 30, 20:15:00 | 49 min | 962 work, 38 stop and none is wrong, [table](invented.md#result) |
| 10,560 hidden devices | 35290012 | [December 30, 23:15:04](https://github.com/HHS-EC-Demons/asic2027/blob/7b72575d3d2e67bbef4b9ddd51d9a5737f3c2b25/docs/signals.md) | December 30, 23:30:00 | 14 min | 10,282 get a right name, 278 none and none a wrong one, [table](signals.md#second-public-lottery) |
| 1,000 languages to learn by ear, in simulation | 35291212 | [December 30, 23:48:27](https://github.com/HHS-EC-Demons/asic2027/blob/e837f195e9d99274bdc19a87860eb38780cd6bef/docs/learn.md) | December 31, 00:30:00 | 41 min | 945 learned, 45 stop and 10 are missed, [table](learn.md#result) |
| 1,000 languages to learn by ear, on three FPGA boards | 35309812 | [December 31, 15:40:35](https://github.com/HHS-EC-Demons/asic2027/blob/832563bd6fec6233866fd54a3a2d9e832f23d74b/docs/board.md) | December 31, 16:00:00 | 19 min | 946 learned, 42 stop, 11 are missed and 1 broke our learner, so this check failed by our own rule, [table](board.md#result-of-this-draw) |
| 11,520 hidden devices | 35368012 | [January 2, 14:34:21](https://github.com/HHS-EC-Demons/asic2027/blob/b6986c9e42321897ae73a45760b2d326c8ac4c36/docs/signals.md) | January 2, 16:30:00 | 1 h 55 min | 11,272 get a right name, 246 none and 2 a wrong one, [table](signals.md#third-public-lottery) |

Dates are from December 2026 and January 2027. A commit carries whatever time its author's computer shows, so this table takes [GitHub's own record](https://github.com/HHS-EC-Demons/asic2027/activity) of when each push arrived. Our lottery is [drand](https://drand.love) quicknet, whose round number tells its second in advance. One command compares both, and needs no login.

```
python3 tools/draws.py
```

## What this does not show

- GitHub's record tells when our rules arrived, and nothing of what we tried before.
- Two of our chips got on a board 41 hours and 40 minutes after their lottery number was public. Our rules name a file of 800,065 bytes by its sha256, and just this file ran.
- After its draw a set is no longer blind, so our later programs play it only as a repeat.
- Our [33 unseen protocols](protocols.md#written-after-our-source-was-frozen) came from a rule and not from a lottery. GitHub got our frozen source 22 minutes before a first program for one of these, but no rule or list before this.
