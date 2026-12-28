# Protocols nobody planned

A public lottery draws 1,000 wire protocols, and our chip has to play both sides of each. These rules were in our repo before this lottery number existed.

## Rules

| Part | Frozen at |
|---|---|
| Chip | `src` at commit 6501428 |
| Assembler and compiler | `tools` at commit cf1f5d8 |
| Generator, model and judge | `invented` at commit cf1f5d8 |
| Lottery | [drand](https://drand.love) quicknet, round 35220987, due December 28, 2026, 13:58:45 UTC |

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

A run on GitHub is pushed before this round is out, and all 12 parts of this run sleep until then. We run this draw once and publish its first result, whatever comes out. Repairs after that count only in another draw from a later round, told as such.

Before these rules we practiced twice on 1,000 protocols from seeds of our own.

| Practice | Works | Stopped | Wrong |
|---|---|---|---|
| [first run](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52266479047) | 953 | 47 | 0 |
| [second run](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52273770503) | 944 | 53 | 3 |

All three wrong ones came from our compiler and are repaired. In one a level went on from a lead into a first word, longer than our compiler had counted, and in two a controller let go of select half a bit early after an answer with two stop bits.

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
python3 invented/draw.py mine 0 5                 # prints 5 protocols from a seed of yours
```
