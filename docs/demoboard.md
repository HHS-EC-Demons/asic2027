# Day one with a finished chip

Winners of this contest get their chip on a demo board, beside an RP2350 which runs MicroPython with Tiny Tapeout's library. This page holds what we do on a first day. Nothing has to be wired, since this RP2350 loads our programs, plays devices on uio0 to uio3 and compares each answer.

```
python3 demoboard/pack.py                             # makes five files, needs numpy
mpremote cp demoboard/build/* :                       # 640 kB onto this board
mpremote exec "import first; first.main()"            # all checks
mpremote exec "import first; first.main('names')"     # one of these
mpremote exec "import first; first.sweep(75)"         # raises our clock until a check fails
```

| Check | What our chip does | What has to come back |
|---|---|---|
| `port` | tells its status 100 times | our version, no thread at work and eight empty queues |
| `memory` | keeps random words, then each bit turned | all 2,559 words of data, tape and programs |
| `pins` | drives each of 14 outputs low and high alone, and reads 13 inputs at both levels | 55 looks |
| `slots` | keeps five numbers in each of 14 threads | all 70 numbers, twice |
| `race` | makes 14 guesses about a secret number, 19 times | a right guess alone, or none if all are false |
| `stops` | runs 14 endless threads, while a host stops some and starts others, 12 times | a call on uo6 from each new thread, and which slots are still at work |
| `sums` | puts 5 numbers through random steps in each of 14 threads at once, 6 times | all 420 numbers, as our software model has them |
| `talk` | sends 4 words from 7 threads to 7 others, 16 times in random line codings | all 448 words |
| `pairs` | finds which of 32 UARTs talks, two guesses at a time, 8 times | each number and 192 bytes |
| `names` | names 36 hidden devices of nine protocols, after we replaced 3 whose 30 ms were too short for a name | each name with its wires, its rate and its bytes |
| `digits` | names 14 drawings sent over an unknown wire | 14 digits |

Before a first check this script lets each wire keep a level for a moment, so a switch which was left on gets named with its pin.

## Tests before a chip exists

MicroPython 1.29.0 and Tiny Tapeout's own library run these files on GitHub, and only what lies below both is ours, a few lines in place of pins, one state machine and a clock, joined to our Verilog. All 11 checks pass there at 60 MHz, and `sweep` passes at each step up to 75 MHz, [run 53336257922](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53336257922).

We also broke this board and this chip in 17 ways, one at a time, such as an output which stays low, a switch left on, a memory bit which stays low or a chip which fails above 72 MHz. Each time a check failed which looks at this part, or our script stopped and named what is wrong.

## How many broken chips these checks would find

We held one wire of our finished gates at 0 or at 1, for each of 39,607 wires, which gives 79,214 broken chips. Each got everything our script sends to a chip, and counts as found once an answer differs from a healthy one.

| Check | Broken chips it finds behind all checks above | All found so far |
|---|---|---|
| `port` | 1,470 | 1.86% |
| `memory` | 5,621 | 8.95% |
| `pins` | 2,153 | 11.67% |
| `slots` | 10,344 | 24.73% |
| `race` | 2,228 | 27.54% |
| `stops` | 86 | 27.65% |
| `sums` | 4,168 | 32.91% |
| `talk` | 28,808 | 69.28% |
| `pairs` | 1,931 | 71.72% |
| `names` | 3,358 | 75.96% |
| `digits` | 1,103 | 77.35% |

So 61,270 of 79,214 come out, and 17,944 would pass a first day, [run 52661292656](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52661292656). Only 1,278 of these still have a name from our source, and 534 of them lie in registers of single threads, spread over all 14, which points at kinds of bursts our checks never play. Healthy gates answered all 59 recordings of these checks as our source does before we counted. A wire which stays at one level is only a model of a broken chip, and slow or joined wires are not in this count.

## A small copy on a real demo board

Tiny Tapeout also sells an FPGA in place of a chip for this demo board, an iCE40UP5K with 5,280 cells. All 14 threads need far more, but a copy with 2 threads has place there, and only `SLOTS` in `src/top.v` differs. It takes 5,101 cells and reaches 14.49 MHz, while we play it at 12 MHz.

```
demoboard/fpga/build.sh                               # makes a design file, needs oss-cad-suite
python3 demoboard/pack.py small                       # puts nine checks into one file
```

[`back.py`](../demoboard/fpga/back.py) reads a circuit back from this finished design file. Our source with 2 threads and this circuit both pass nine checks behind MicroPython and Tiny Tapeout's library, [run 52634719014](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52634719014). `names` and `digits` need more threads. Our final source passes all nine both ways too, [run 53338547089](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53338547089).

On December 31, 2026, 23:41 UTC, this same design file, sha256 `51a988f75e30fc23a42e8034dc9a93e826387cc1e7b62b018d4aae78e4656a84`, went to [a real demo board](https://tinytapeout.fpgas.online/board/fpga-4/) which fpgas.online lends for free. All nine checks passed at a first try, and here is [our raw log](bench/small_20261231_234146.log).

| Check | On a real demo board |
|---|---|
| `port` | 100 of 100 |
| `memory` | 0 of 2,559 words wrong |
| `pins` | 23 of 23 looks |
| `slots` | 2 of 2 threads, twice |
| `race` | 7 of 7 |
| `stops` | 12 of 12 |
| `sums` | 60 of 60 numbers |
| `talk` | 16 of 16 |
| `pairs` | 8 of 8 |

So a real RP2350 with MicroPython and Tiny Tapeout's library starts our chip, loads programs and hears right answers over a real demo board. This says nothing about 60 MHz or about 14 threads.
