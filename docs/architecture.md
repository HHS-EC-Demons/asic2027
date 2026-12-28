# Architecture

To use a wire protocol emulator you usually have to name a protocol, a rate and a wire order first. Our chip can start with none of all three, because a thread splits into copies, each copy holds one guess, and hardware removes a copy on a clock which proves its guess false.

```mermaid
flowchart LR
  pads[19 wires] --> sync[2 flop sync]
  sync --> slots[14 thread slots, each with its own port]
  sync --> tape[tape, 512 words]
  tape --> slots
  slots -->|failed claims| family[family logic]
  family -->|remove or free| slots
  slots -->|only a lone survivor| pads
  imem[512 instructions] --> pipe[shared pipeline]
  slots <--> pipe
  pipe <--> dmem[shared words, 8 queues, private pages]
  host[SPI host] <--> dmem
  host --> imem
```

## Split between port and pipeline

Every slot holds a port and a set of registers. A port runs one burst, which is up to 16 repeats of two events, and an event waits for a time or an edge, then drives, samples or checks a wire. Times count from its last event and not from an instruction, so a program may run late without moving an edge. If an event does fire late, a sticky flag records so.

One pipeline serves all slots in turn, with a stage each to pick a ready slot, read registers, execute and write back. A slot can issue every 3 clocks, and all 14 slots share 60 million instructions per second. Compute speed therefore changes with load, while port timing does not, and `test/test_isolation.py` checks one waveform clock by clock beside 13 busy threads.

## Guesses

`fork 14` copies registers, wire settings and pending drive state into 13 free slots at once. Registers of a parent travel to all copies at once in 7 pairs, down its own pipeline and over wires instructions already use, so a copy needs hardly any wiring of its own. A pair takes a clock no thread needs, or every other clock if all are needed, so other threads keep at least half their speed and bursts never notice. Copies of one parent form a family.

A claim can sit in a branch, in a received bit, in a start or stop bit, in bit stuffing, or in silence. Family logic looks at all failed claims at once and applies three rules.

1. A failed copy goes if any copy of its family still stands
2. If all fail together, one stays, drops its pending pin changes and jumps to its handler
3. A copy with no family left is alone, and only then may it change a pin, write shared memory, or use a queue

Rule 3 lets a guess transmit early. A copy may drive a reply into pending state, and these levels reach pads on a clock where a last rival fails, or never.

## Gain from guessing

An SPI flash must answer right after a command ends. `flash_guess` guesses with six copies before this moment, where four hold an answer each and two only stay as rivals, so no early answer gets out. `flash_plain` starts work once a command is known.

| Command | One thread | Six guesses |
|---|---|---|
| 9F, read id | 2.84 MHz | 11.49 MHz |
| 05, read status | 2.52 MHz | 11.49 MHz |
| 03, read | 4.02 MHz | 5.71 MHz |
| 0B, fast read | 2.84 MHz | 18.31 MHz |

Each is a highest clock where 20 frames at random clock phases read back right in `test/test_flash.py`. A frame needs 250 ns from select to first clock, and miso is already driven during a dummy byte of 0B. Helper threads answer 0B without a guess, since its dummy byte leaves time. Guessing needs 1.2 us between frames, and one thread needs 0.4 us.

A receiver which starts with eight rates, `uart_guess`, needs this many bits of a line at an unknown rate before one copy is left. Each cell holds a median and a worst case of five messages, from `test/test_converge.py`.

| Baud | Random bytes | English text |
|---|---|---|
| 921600 | 19.0, 36.0 | 24.1, 36.0 |
| 460800 | 19.0, 30.0 | 30.0, 42.0 |
| 230400 | 10.6, 22.6 | 22.6, 33.0 |
| 115200 | 11.3, 22.6 | 22.6, 33.0 |
| 57600 | 11.2, 22.6 | 16.5, 22.6 |
| 38400 | 19.0, 27.1 | 10.2, 11.5 |

No byte is lost meanwhile, because every copy receives while its guess stands. Some short byte patterns with pauses fit two rates, and then two copies stay until a later byte tells.

## Tape

A guess made late has already missed its data. So a recorder stores each change of four wires with its duration, and `rewind` lets all listeners hear a marked moment again at up to 128 clocks per clock. Threads in tape mode count tape time, so their bit timing needs no change.

Tape time stops while a listener computes and speeds up again until play reaches real time. A program can therefore test 124 guesses in 11 rounds, as `programs/identify.s` does, or 256 in 23 rounds, as `programs/nine.s` does, then decode from a first recorded byte.

## Sizes

| Part | Size |
|---|---|
| threads | 14, one shared pipeline |
| program | 512 instructions of 32 bits |
| data | 512 words of 16 bits, with 128 shared, 8 queues of 16, and 16 private per slot |
| tape | 512 words, one for each change of four wires |
| wires | 8 two way, 6 out, 5 in, 4 on chip |
| clock | 60 MHz |

## Choices

| Choice | Reason |
|---|---|
| Copies hold all state in flops | a fork takes as long for 13 copies as for 1 |
| Failure removes a copy, no compare step | losers cost no instructions |
| Two events in a burst | covers clock plus data, Manchester halves and bit center plus edge |
| Edges sample one clock earlier | data may change on its own clock edge |
| Three small memories | tape, program and data each need a port every clock |

## Checks

| Claim | Where |
|---|---|
| A copy with rivals never reaches a pin, a queue or shared memory | `formal/core_props.svh`, proved for any length of run with 4 slots |
| A wrong copy goes on a clock where its claim fails | `formal/core_props.svh` |
| An event fires on its clock or sets `late` | `formal/thread_props.svh` |
| Proofs notice bugs | `formal/plant.py` plants 51 bugs, one at a time |
| Tests notice bugs | `test/mutants.py` changes one symbol of RTL at a time |
| Hardware matches docs/isa.md | `test/` |
| Random programs match a separate model on every clock, also beside a busy host | `test/test_fuzz.py`, `test/test_loose.py` |
| A host's words arrive beside 14 busy threads, whatever its last frame was | `test/test_host_random.py` |
| Finished gates equal this source for any input from any state | `formal/equal.py` |
| Each signal wire over a memory touches one of its pins and no other wire | `.github/stripes.py` |
| Protocols work at their rates | `docs/protocols.md` names a test for each |
| Outside decoders read each protocol as we do | `test/referee.py` |
