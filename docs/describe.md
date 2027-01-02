# Describe a protocol

About ten lines of text describe a wire protocol, and `tools/describe.py` writes a program for our chip from this text, once as controller and once as device. RTL stays as made.

```
# a soil probe on one wire
wires   data
code    manchester rise
rate    250000 1.5%
rest    high
lead    10101011
send    to:8=0x51 count:4=1..8 word:12*count check
reply   after 3..9 status:4=1 word:12*count=word+341 check
check   crc 8 poly 0x2F init 0xFF
gap     12
```

```
python3 tools/describe.py invented/probe.txt controller -o probe.s
python3 tools/describe.py invented/probe.txt device
```

Where a simple program is too slow, describe.py writes [another kind](invented.md#programs-for-tight-times). If our chip cannot run a protocol, describe.py names a limit in place of a program.

A page at https://asic2027.netlify.app/lab.html#view=invent takes this text too. A JavaScript copy of our compiler writes both programs there, two of our chips play these programs on shared wires, and a visitor can flip any bit to see which chip notices. Learn by ear lets our chip listen to two modelled strangers, [our learner](learn.md) writes a description from what was heard, and Replace chip A gives chip A a program made from this description alone. `web/test/ear.mjs` plays this with one drawn protocol after another. `web/test/describe.mjs` compares both compilers, and `web/test/pair.mjs` lets two chips talk in one drawn protocol after another. Check [`pair`](board.md#two-of-our-chips-in-one-fpga) does so with all 1,000 drawn protocols, for two chips inside one FPGA.

Both programs can play against a model of their other side, in our Verilog and without a chip.

```
sh invented/build.sh                              # once, needs docker, g++ and python3
python3 invented/run.py try invented/probe.txt
controller works, 103 program words
device works, 96 program words
```

## Name a protocol

`tools/which.py` puts guesses for up to 13 descriptions into one program. Each guess listens on uio0 to uio3 and ends on a clock where a level, a time, a constant or a check is false, and one whose frames hold 24 right bits gives its number to queue 1. Then all words it hears follow there. Queue 1 gets 0xffff before each try, once all wires rested as long as between two frames, and 0 after a try in which no guess fits.

```
python3 tools/which.py invented/probe.txt mine.txt -o names.s
```

Our model can hide each of these on four wires, and a host then reads a name from our Verilog.

```
python3 invented/name.py try invented/probe.txt mine.txt
invented/probe.txt gets words from a next frame on, named after 3.5 ms
```

## Lines

Text after `#` is a note, and numbers are decimal, `0x` or `0b`.

| Line | Meaning | If left out |
|---|---|---|
| `wires` | roles of uio0, uio1 and so on, from `data`, `back`, `clock` and `select` | needed |
| `code` | how one bit looks, see below | needed |
| `rate` | bits a second, or units a second in `pulse`, then how far a clock on another side may be off | 1% off |
| `rest` | level between frames, `high` or `low` | `high` |
| `order` | which bit of a field goes first, `high` or `low` | `high` |
| `lead` | bits before a frame in order of time, or a mark and a space in units for `pulse` | none |
| `parity` | `even` or `odd`, one more bit behind every word, a check too, or behind every character in `uart` | none |
| `stuff` | after a run of so many `ones`, `zeros` or `equal` bits comes one opposite bit, also behind a run which ends a frame, counted from first bit after a lead | none |
| `select` | active level, then bits it leads and lags a frame, such as `low 2 1` | none, 1 and 1 |
| `send` | fields a controller sends | needed |
| `reply` | `after` and bits a device takes to answer by a clock of this device, such as `2..6`, then fields | no answer |
| `check` | how a check is made, see below | needed if a frame has one |
| `gap` | bits of rest between two exchanges, counted while a select wire is off | 8 |

## Codes

| Code | A bit |
|---|---|
| `plain` | level is this bit, high for 1 |
| `flip 1` `flip 0` | level flips at start of a 1, or of a 0 |
| `manchester rise` `fall` | a 1 rises in its middle, or falls, and a 0 does opposite |
| `biphase 1` `0` | level flips at start of every bit, and in middle of a 1, or of a 0 |
| `uart 8 stop 1` | characters of so many bits, one start bit opposite of rest, stop bits at rest, a 1 looks like rest |
| `pulse 1 1 1 3 stop 1` | mark and space of a 0, then mark and space of a 1, in units, then a last mark if there is a stop |
| `clock first` `second` | a receiver takes a bit at first edge of a clock, or at second, and a sender changes a bit at another edge |

A line goes back to `rest` at end of a frame. A mark is a level opposite of rest, a space is at rest. In `plain`, `flip`, `manchester` and `biphase` a lead is needed, and its first bit has to leave rest or flip. In `uart` and `clock` a lead is a constant field.

## Fields

| Item | Meaning |
|---|---|
| `op:4` | 4 bits, any value, 1 to 32 bits are allowed |
| `op:4=9` | a constant, and a device stays silent if another value comes |
| `count:4=1..8` | a value from 1 to 8 |
| `word:12*5` | 5 words |
| `word:12*count` `word:12*count+1` | as many words as an earlier field says, or one more, one field of a frame can repeat |
| `check` | a check over all fields before it, without parity and stuffed bits |

A field of a reply says what a device answers. `=op` copies a field, and `=op+1`, `=op-1` or `=op^5` change it, from left to right. `=memory[reg+1]` reads one of 64 shared words of 16 bits, data words 0 to 63 of our chip, and a place wraps at 64. A repeated field walks with a repeated field of a request, or on through memory, and above 16 bits each word of memory is a low half, then a high half.

## Checks

| Check | Meaning |
|---|---|
| `crc 8 poly 0x2F` | 3 to 16 bits, `init` is a first value, `refin` takes low bit of each field first, `refout` turns a result around, `xor` changes it at last |
| `sum 8` | sum of all fields in pieces of 8 bits from low end, 1 to 16 bits, `init`, `negate` for a sum of zero, `xor` |
| `xor 8` | same with xor |

## Numbers

| Number | From | To |
|---|---|---|
| bits of a field | 1 | 32 |
| words of a repeated field | 0 | 999 |
| bits of a lead | 1 | 64 |
| bits of a `uart` character | 3 | 15 |
| stop bits of a `uart` character | 1 | 4 |
| units of a mark or space | 1 | 1,000 |
| run before a stuffed bit | 2 | 16 |
| bits a select leads or lags | 0 | 1,000 |
| bits before an answer | 0 | 10,000 |
| `gap` | 1 | 10,000 |
| clock error | 0% | 20% |

A line with a mistake is named with what may stand there. A rate has no limit here, since our compiler counts clocks and names a rate our chip cannot reach.

## Times

A clock on another side may be off by a stated percentage, and each level change may stray a tenth of a bit, a tenth of half a bit in `manchester`, `biphase` and `clock`, or a tenth of a unit in `pulse`. A receiver counts from each level change. Our chip counts whole clocks of 16.7 ns, and what this takes away counts as stray.

On a shared wire a sender lets go within three quarters of a bit after its frame, or of a unit in `pulse`. In `clock` a device answers after an exact number of clocks, and a controller gives a clock during all of this.

On a real board our chip may see an edge which passed a pin one clock early or late on top of this. Our compiler does not count this clock, which matters [on a few of our fastest lines](invented.md#distances-and-practice).

## Host

A program starts at word 0. Polynomial 0 is printed by describe.py if there is a crc.

| Role | Queue 0 | Queue 1 |
|---|---|---|
| controller | all fields of `send` but constants and check, 16 bits a word, above 16 bits low half first | 0 after a good exchange, then fields of `reply` but constants and check, 1 after a broken answer, 2 if no answer came |
| device | nothing | fields of `send` but constants and check for each good frame, or 0 if there are none |

A host reads one value in about 260 clocks, and our chip holds 16 of these, so a device which hears short words back to back at high rates needs a pause now and then.

A host may use memory and queues while a program runs. Each such turn holds one instruction up for a clock, if this instruction wants memory at this same moment. Two turns come [at least 36 clocks apart](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53303949780), and our compiler leaves time for as many as fit into each stretch of a program. It leaves no time for other threads, for loading a next program or for reading registers, so a program with [tight times](invented.md#programs-for-tight-times) needs our chip for itself until it is done.

In `clock` a silent device reads as an answer of 0s if its wire rests low, and a check with neither `init` nor `xor` is 0 for 0s too, so a controller then gives 0 as after a good exchange, which an `init` other than 0 prevents.
