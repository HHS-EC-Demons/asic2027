# Protocols nobody planned

A public lottery draws 1,000 wire protocols, and our chip has to play both sides of each. These rules were in our repo before this lottery number existed.

## Result

[Our only run](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52303448048) of this draw ended on December 28, 2026, 15:05 UTC. Of 1,000 protocols 947 work, 50 are stopped by a stated limit and 3 are wrong, and [round35220987.csv](../invented/round35220987.csv) has a line for each.

| Code | Works | Stopped | Wrong |
|---|---|---|---|
| clocked | 291 | 23 | 0 |
| async characters | 157 | 3 | 1 |
| pulse width or distance | 139 | 5 | 0 |
| Manchester | 109 | 6 | 2 |
| plain levels | 94 | 4 | 0 |
| biphase | 88 | 3 | 0 |
| flips | 69 | 6 | 0 |
| all | 947 | 50 | 3 |

| Bits a second | Works | Stopped | Wrong |
|---|---|---|---|
| 1,000 to 9,999 | 259 | 0 | 0 |
| 10,000 to 99,999 | 295 | 0 | 0 |
| 100,000 to 999,999 | 268 | 2 | 1 |
| 1 to 2 million | 70 | 7 | 0 |
| 2 to 3 million | 30 | 10 | 2 |
| 3 to 4 million | 25 | 31 | 0 |

All 1,934 planted mistakes were noticed. A controller works in 981 protocols and a device in 950, half of all 1,934 programs take 94 words or fewer, and a longest one takes 338 of 512.

All 50 stops are about timing, and in 34 of these one role still works.

| Protocols | Limit |
|---|---|
| 28 | a next bit is due before our program has it ready |
| 7 | our program is still behind when an answer is due |
| 4 | a sample stands too close to a level change |
| 4 | our program falls further behind with each frame |
| 4 | a long level is counted in whole clocks and ends too far off |
| 2 | both clocks drift too far apart in a long level |
| 1 | an answer may come before our program listens |

All three wrong ones are faults of our compiler and none of our chip.

| Number | What was wrong |
|---|---|
| 62 and 394 | after a frame with a wrong bit our device plays a pause at normal speed, so its program stays behind and a next answer comes too late |
| 684 | an answer may hold a check alone, and then our controller gives it 3 bits of time where 7 are allowed |

## Rules

| Frozen part | First draw | Second draw | Names |
|---|---|---|---|
| Chip | `src` at commit 6501428 | same | same |
| Assembler and compiler | `tools` at commit cf1f5d8 | `tools` at commit 8e4d7fb | `tools` at commit 432ed60 |
| Generator, model and judge | `invented` at commit cf1f5d8 | `invented` at commit 8e4d7fb | `invented` at commit 432ed60 |
| Round of [drand](https://drand.love) quicknet | 35220987, due December 28, 2026, 13:58:45 UTC | 35223202, due December 28, 2026, 15:49:30 UTC | 35223432, due December 28, 2026, 16:01:00 UTC |

`invented/draw.py` turns this number into 1,000 descriptions of about ten lines, written as in [describe.md](describe.md). `tools/describe.py` turns each into two programs, one for a controller and one for a device, and nobody reads or edits a program. Verilator then runs our Verilog with each program against a model of its other side, which reads a description by itself and shares no code with our compiler.

Each program plays 4 to 8 exchanges with random values and random answer times. A clock on its other side is off by a stated error, fast in one exchange and slow in a next one, and every level change strays by up to a tenth of a bit, of half a bit in clocked, Manchester and biphase codes, or of a unit in pulses.

| Exchange | What has to happen |
|---|---|
| fewest words, most words, then two random ones | every level, time and value is right, a shared wire is free in time, and a host gets every value |
| one wrong bit, where a check or a parity bit covers it | a device stays silent, or a controller tells its host |
| a wrong constant | a device stays silent |
| no answer | a controller tells its host |

A good exchange follows each of these last three.

Then each program plays once more against a model with one planted mistake, such as another polynomial, bit order, constant, parity, rate, lead, clock edge, select level or answer time, and our chip or our judge has to notice.

| Verdict | Meaning |
|---|---|
| works | both roles pass, and both planted mistakes are noticed |
| stopped | our compiler names a limit for one role or both, and a role with a program passes as above |
| wrong | anything else |

A run on GitHub is pushed before this round is out, and all 12 parts of this run sleep until then. We run this draw once and publish its first result, whatever comes out. Repairs after that count only in another draw from a later round, told as such. Our second draw came after repairs of all three wrong ones above, in commits 5d0fdfa, 9ac0317 and 39538ed, and follows these same rules.

Before these rules we practiced twice on 1,000 protocols from seeds of our own.

| Practice | Works | Stopped | Wrong |
|---|---|---|---|
| [first run](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52266479047) | 953 | 47 | 0 |
| [second run](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52273770503) | 944 | 53 | 3 |

All three wrong ones came from our compiler and are repaired. In one a level went on from a lead into a first word, longer than our compiler had counted, and in two a controller let go of select half a bit early after an answer with two stop bits.

## A name for each

A third draw hides one protocol after another on four wires, and our chip has to name each. `tools/which.py` writes programs from all 1,000 descriptions, each program holds guesses for up to 13 protocols, and a host loads one program after another until our chip gives a number. A model of both sides talks all this time with random values and pauses, and with clock errors as above. Every fifth protocol of this draw hides, and so do 20 from another seed which no program knows.

| Result | Meaning |
|---|---|
| words from a first frame on | right name, then all words since a first frame which our chip heard |
| words from a next frame on | right name, then all words from a later frame on |
| no words to tell | right name of a protocol which sends constants alone |
| words lost | right name, but words are missing or wrong |
| no name | no program gives a number, though a host loads all of these 3 times |
| wrong name | a number of another protocol, or any number for one which no program knows |
| no guess | `which.py` names a limit before a run, since frames hold too few bits which have to be right, or a replay cannot catch up, or a level within a frame lasts as long as a pause between two |

We run this once as well and publish a first result. [Practice](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52312470171) stopped early to free machines, with 34 right names for 34 hidden protocols and no name for 4 others which no program knew.

## What a draw holds

Shares come from 4,000 protocols of a practice draw.

| Part | Choices |
|---|---|
| Bits | 29% clocked at either edge, 17% async characters, 16% pulse width or distance, 12% Manchester, 10% plain levels, 8% biphase, 7% flips |
| Wires | 45% with 1 wire, 29% with 2, 17% with 3, 9% with 4, in any order |
| Answer | 75%, a third of all on a wire of its own |
| Select | 29%, active low or high, 1 to 4 bits before and after a frame |
| Rate | 1,000 to 4,000,000 bits a second on a log scale, or units a second for pulses, 70% round numbers |
| Clock error | 0.1% to 5%, as far as a perfect receiver can stand it |
| Rest and order | high or low, high bit or low bit first |
| Stuffing | 70% of plain and flip codes, after 3 to 7 bits |
| Fields | address, operation, number, register, count and words, in any order, 1 to 32 bits each |
| Words | 0 to 17 of 3 to 32 bits, frames of 8 to 560 bits, and a count often sets their number |
| Check | 45% crc of 4 to 16 bits with any polynomial, start value, final xor and reflection, 19% sum, 11% xor |
| Parity | 35% of characters and 20% of words elsewhere |
| Answer | after 0 to 16 clocks, or within a window of 1 to 48 bits, with copies, sums and xors of what was sent, or words from memory at a place which was sent |

## What a draw leaves out

Acknowledge bits within a frame, several controllers, clock stretching, several data wires side by side, Miller and block codes, whitening, several kinds of request, checks of a header alone, noise and analog levels. [protocols.md](protocols.md) lists real protocols with most of these.

## Who did this first

[Chameleon](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/main/docs/random-protocols/README.md) drew 1,000 codes for one wire and one direction from this same lottery, and we took frozen commits, a future round and planted mistakes from there. [MarcosAsh](https://github.com/MarcosAsh/protocol-emulator/blob/main/docs/flexibility.md) played 24 invented exchanges, [Lyrebird](https://github.com/xiuruichen/Jane-Street-ASIC) 32, [Tessera](https://github.com/Het-Bhavsar/tessera/blob/main/blind/README.md) 8 protocols from a drand round, and [tt-polyglot](https://github.com/as5161/tt-polyglot) 200 random codes.

## Run it

```
sh invented/build.sh
python3 invented/run.py play round35220987 1000 --out part.json
python3 invented/run.py table part.json
python3 invented/name.py hide round35223432 1000 --each 5 --out names.json
python3 invented/name.py table names.json
python3 invented/draw.py mine 0 5                 # prints 5 protocols from a seed of yours
```
