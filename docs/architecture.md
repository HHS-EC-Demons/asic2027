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

![A false claim clears a bit of one slot, a last copy has no rival left, and a gate lets a waiting answer out, 4 clocks after a wire moved](kill.svg)

One comparator for each pair of slots, 91 in all, tells who are rivals, see `src/family.v`. So rule 1 takes one clock for 2 copies or 14, and a held answer reaches a pin 4 clocks after a wire moved. [hardcaml.md](hardcaml.md#a-guess-which-ends) prints waves of such an end.

## Gain from guessing

An SPI flash must answer right after a command ends. `flash_plain` starts work once a command is known. `bench/flash_early.s` is our best single thread, which reads a bit, branches as soon as bits tell two commands apart, and claims all others. `flash_guess` guesses with four copies, where one expects 9F, one expects 05, and two expect 03 with an even and an odd address.

| Command | `flash_plain` | `flash_early` | `flash_guess` | `flash_early`, pads 10 ns | `flash_guess`, pads 10 ns | `flash_guess`, pads 20 ns |
|---|---|---|---|---|---|---|
| 9F, read id | 2.84 MHz | 7.21 MHz | 11.49 MHz | 7.21 MHz | 11.49 MHz | 10.84 MHz |
| 05, read status | 2.52 MHz | 7.21 MHz | 11.49 MHz | 7.21 MHz | 11.49 MHz | 10.84 MHz |
| 03, read | 4.02 MHz | 4.02 MHz | 5.71 MHz | 4.02 MHz | 5.71 MHz | 5.39 MHz |
| 0B, fast read | 2.84 MHz | 6.41 MHz | 18.31 MHz | 6.41 MHz | 15.37 MHz | 13.68 MHz |

Each is a highest clock where all of 32 frames, spread evenly over phases of our own clock, read back right in `test/test_flash.py`, and clocks go up in steps of 6 percent. [Finished gates](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52741046225) give equal values in our first three columns. Our last three columns come from `test/test_flash_pads.py`, which slows each pad down, since Tiny Tapeout estimates 10 ns for a round trip through pads and mux. A frame needs 250 ns from select to first clock, and miso is already driven during a dummy byte of 0B. Helper threads answer 0B without a guess, since a dummy byte leaves time. Guessing needs 1.0 us between frames, and one thread needs 0.4 us.

A single thread needs a bit before it can branch, and only then sets up a next burst, so above 7.21 MHz a clock edge passes in between. A guess has nothing to look up, so each next burst waits ready behind a last one. Its event `do 1 { rise: is1 d0 }` claims a last command bit and sends a first answer bit, and this answer leaves only if this claim holds, 51 to 67 ns after this bit.

All three programs move miso within 5 clocks after a rise of sck and not at a fall, which leaves more time for a next bit. So a controller has to take each bit at a next rise, as in modes 0 and 3, and one which takes bits at a fall reads each bit one place late.

Up to December 30, 2026 `flash_guess` used six copies, where two more expected 9E and 04, held no answer and only kept pins locked until a last bit. This older version reached 11.49 MHz without pads and 10.22 MHz with pads of 10 ns for 9F and 05, [run 52694677143](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52694677143), and answered after 67 to 83 ns. Our first five runs on [real boards](board.md) used this older version, which answered there after 6 clocks or 100 ns. In our sixth run four guesses answered after 5 clocks or 83 ns, and `flash_plain` after 24 clocks or 400 ns.

A receiver for an unknown rate starts with eight rates and keeps one. `test/test_soon.py` sends it messages which begin with each of 256 bytes and go on with 13 random ones, fewer messages at slow rates, and counts bits from a first fall until one copy is left. For comparison, a best possible listener sees all edges at once and ends a rate as soon as no byte can fit, where each edge may lie a quarter of a bit off as in our programs. Each cell holds a median, nine in ten and a worst case.

| Baud | Messages | Best possible listener | `uart_guess` | `uart_soon` |
|---|---|---|---|---|
| 921600 | 256 | 2.0, 7.0, 17.0 | 24.0, 48.0, 60.0 | 2.3, 9.5, 38.0 |
| 460800 | 256 | 10.5, 24.5, 51.5 | 14.6, 30.0, 114.0 | 10.6, 24.6, 54.0 |
| 230400 | 128 | 12.3, 24.6, 44.6 | 14.6, 28.5, 57.0 | 14.6, 24.6, 44.6 |
| 115200 | 128 | 12.3, 24.6, 44.6 | 14.6, 27.3, 57.0 | 14.6, 24.6, 44.6 |
| 57600 | 32 | 10.3, 24.6, 38.6 | 16.5, 28.5, 38.6 | 16.5, 28.5, 38.6 |
| 38400 | 32 | 6.0, 11.0, 20.0 | 11.0, 20.2, 35.0 | 11.0, 19.0, 35.0 |
| 19200 | 16 | 6.0, 11.0, 17.0 | 6.5, 11.5, 17.5 | 6.5, 11.5, 17.5 |
| 9600 | 8 | 4.6, 4.6, 4.6 | 4.6, 4.6, 4.6 | 4.6, 4.6, 4.6 |

`uart_soon` ends a wrong guess on a first rise inside its start bit, by a guard. A spike there ends a right guess too, so `uart_guess` suits a noisy line better. With letters of English text `uart_guess` needs a median of 10.2 to 30.0 bits and at most 42.0, from five messages at each of six rates in `test/test_converge.py`.

No byte is lost meanwhile, because every copy receives while its guess stands. Some short byte patterns with pauses fit two rates, and then two copies stay until a later byte tells.

## What each rule is worth

`bench/rules.py` takes one rule at a time out of our source, by a change of one line. Then `nine` of commit adecd80 names all 864 hidden devices of [an earlier blind test](signals.md#made-traffic) again, and `test/test_rules.py` sends `flash_guess` 160 commands which it knows and 40 which it does not know, at 2 MHz.

| Our chip without | Devices with a right name | Devices without a name | Known commands answered right | Unknown commands left alone |
|---|---|---|---|---|
| nothing | 850 | 14 | 160 | 40 |
| rule 1, so no false claim ends a copy | 311 | 553 | 40 | 40 |
| rule 2, so no copy stays if all fail | 0 | 864 | 2 | 40 |
| a part of rule 2, so a last copy keeps its pending pin change | 850 | 14 | 160 | 40 |
| rule 3 for pins | 850 | 14 | 151 | 40 |
| rule 3 for queues and shared memory | 850 | 14 | 160 | 40 |

No chip gave a wrong name. Without rule 1 a copy with a name still ends all others by `cut`, so 311 devices get one. A listener drives no pin, so only our flash shows a worth of rule 3 for pins. All 9 wrong answers there are reads, 9 of 40, where a copy with a wrong address sends a first bit before a last address bit ends this copy. An older `flash_guess`, whose copies sent first bits ahead of their last claim, gave [no right answer](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52525960155) without this rule and 120 without a part of rule 2. `nine` ends all rivals before it writes a name and `flash_guess` writes nothing, so our last row shows no difference, and this part of rule 3 only guards against mistakes in other programs.

## Tape

A guess made late has already missed its data. So a recorder stores each change of four wires with its duration, and `rewind` lets all listeners hear a marked moment again at up to 128 clocks per clock. Threads in tape mode count tape time, so their bit timing needs no change.

Tape time stops while a listener computes and speeds up again until play reaches real time. A program can therefore test 124 guesses in 11 rounds, as `programs/identify.s` does, or 268 in 24 rounds, as `programs/nine.s` does, then decode from a first recorded byte.

## What guessing costs

`bench/cost.py` takes tape, rivals and claims out of our source one after another, and Tiny Tapeout's own tools lay out each chip up to timing after wiring, always with 14 threads.

| Chip | Cells | Area of cells | Share of our chip | Highest clock, slow silicon |
|---|---|---|---|---|
| our chip | 40,096 | 652,202 um2 | 100.0% | 63.1 MHz |
| no tape | 37,986 | 623,333 um2 | 95.6% | 61.2 MHz |
| no tape and no rivals | 34,845 | 580,757 um2 | 89.0% | 65.1 MHz |
| no tape, no rivals and no claims | 31,084 | 520,651 um2 | 79.8% | 66.0 MHz |

So guessing takes 20.2 percent of our cells' area. Our tape also has a memory of 512 words, which is no part of this area, while a last chip here still copies threads by `spawn`. All 4 chips send and hear a UART in [this run](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52715369312), which GitHub marks as failed only because a last step of ours counted lines of a result file in place of tests.

## Sizes

| Part | Size |
|---|---|
| threads | 14, one shared pipeline |
| program | 512 instructions of 32 bits |
| data | 512 words of 16 bits, with 128 shared, 8 queues of 16, and 16 private per slot |
| tape | 512 words, one for each change of four wires |
| wires | 8 two way, 6 out, 5 in, 4 on chip |
| clock | 60 MHz |

| Threads | Cells | Area of cells | Core in use | Highest clock, slow silicon | Finished layout |
|---|---|---|---|---|---|
| 8 | 23,080 | 369,965 um2 | 44.7% | 63.7 MHz | [52001540944](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52001540944) |
| 12 | 32,379 | 520,693 um2 | 57.2% | 64.9 MHz | [52044666905](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52044666905) |
| 14 | 37,581 | 603,195 um2 | 64.0% | 61.8 MHz | [52062377432](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52062377432) |
| 14, after our last repairs | 40,096 | 652,202 um2 | 68.1% | 63.1 MHz | [52412428710](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52412428710) |

Sources of our first three rows differ only in their number of threads, so one more thread takes about 38,900 um2, where one of our 32 tiles has 37,800 um2.

## Choices

| Choice | Reason |
|---|---|
| Copies hold all state in flops | a fork takes as long for 13 copies as for 1 |
| Failure removes a copy, no compare step | losers cost no instructions |
| Two events in a burst | covers clock plus data, Manchester halves and bit center plus edge |
| Edges sample one clock earlier | data may change on its own clock edge |
| Three small memories | tape, program and data each need a port every clock |
| No filter on our inputs | a filter would delay every answer, so a program adds one with `clean`, and only for a wire whose edges are slow |

## Earlier ideas

| Idea | Where it was before | What differs in our chip |
|---|---|---|
| Threads take turns on one pipeline | [barrel processors](https://en.wikipedia.org/wiki/Barrel_processor), such as chips by XMOS with eight threads per core for Ethernet, USB and audio | threads may be rivals, and hardware ends a wrong one |
| A small engine beside a processor keeps times of pins | PIO of an [RP2350](https://www.raspberrypi.com/documentation/microcontrollers/rp2350.html), and [ports of XMOS chips](https://cdn.sparkfun.com/datasheets/Components/General%20IC/XS1-Port-I-O-TimingX5821A.pdf) | an event can carry a claim, and a delay counts from when a last event was due |
| Work begins before a condition is known, and wrong work is thrown away | [speculative execution](https://en.wikipedia.org/wiki/Speculative_execution) of a branch | a condition is a level of a wire at an exact time, and up to 14 guesses run at once |
| Many readings of one input run side by side | nondeterministic automata, in hardware as [Micron's Automata Processor](https://www.cs.virginia.edu/~skadron/Papers/wang_APoverview_CODES16.pdf) | each reading is a program of its own, runs in real time and may drive wires once no rival is left |

## Options we dropped

With 16 threads our router still had 445 wiring errors after 65 rounds, where 14 threads with equal settings had none after 6 ([51999511232](https://github.com/HHS-EC-Demons/asic2027/actions/runs/51999511232)).

Each row below compares two rough layouts with equal settings, and a dropped option takes more room for wires. Overflow counts wires for which a rough route has no room.

| Dropped | Cells | Room for wires in use | Overflow | Kept | Cells | Room for wires in use | Overflow | Runs |
|---|---|---|---|---|---|---|---|---|
| a fork copies all registers at once, over wires of its own | 0.570 mm2 | 60% | 2,127 | copies go down our pipeline | 0.540 mm2 | 50% | 9 | [51946374442](https://github.com/HHS-EC-Demons/asic2027/actions/runs/51946374442), [51948835902](https://github.com/HHS-EC-Demons/asic2027/actions/runs/51948835902) |
| a fork copies registers in three parts, over wires of its own | 0.582 mm2 | 65% | 6,013 | copies go down our pipeline | 0.540 mm2 | 50% | 9 | [51947183688](https://github.com/HHS-EC-Demons/asic2027/actions/runs/51947183688), [51948835902](https://github.com/HHS-EC-Demons/asic2027/actions/runs/51948835902) |
| each thread picks its own registers, with 14 threads | 0.495 mm2 | 69% | 26,715 | one place picks registers for all threads | 0.482 mm2 | 58% | 1,965 | [51996921602](https://github.com/HHS-EC-Demons/asic2027/actions/runs/51996921602), [51998300670](https://github.com/HHS-EC-Demons/asic2027/actions/runs/51998300670) |
| a flop tells one clock sooner which thread is alone | 0.545 mm2 | 54% | 2,348 | logic tells which thread is alone | 0.545 mm2 | 50% | 71 | [51956948384](https://github.com/HHS-EC-Demons/asic2027/actions/runs/51956948384) |

We tried these on December 26, 2026 with 16 threads where a row names no other number, so before our later repairs. Sources in row three also differ in how a thread wakes on a queue.

A slot whose thread waits needs no clock, so on January 1 and 2, 2027 we tried one more clock gate for each of our 14 slots. Overflow counts as above, and a row names its best try.

| Clock gates for slots | Tries | Overflow | Runs |
|---|---|---|---|
| none, which we kept | 1 | 43 | [53264280889](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53264280889) |
| each slot is a module behind one gate | 1 | 4,376 | [53156721739](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53156721739) |
| one gate for each slot in front of its registers and its other clock gates | 5 | 2,356 | [53159480931](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53159480931), [53163683259](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53163683259), [53238880653](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53238880653) |
| one gate for each slot in front of registers which have no gate yet | 9 | 1,927 | [53246794318](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53246794318), [53250091273](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53250091273) |
| either of both, and our placer does not pull registers of a slot together | 12 | 1,396 | [53251011665](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53251011665) |
| gates of row four placed as in row five, and cells move once more for shorter wires | 6 | 294 | [53253976661](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53253976661) |

One layout with an overflow of 2,458 still had 231 wiring violations after 64 rounds ([53162443496](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53162443496)), and ours with 43 had none after 8. Our last row may well fit. Its best try also changes our source, so it needs new proofs and a new copy in Hardcaml, and we have not measured how much power it saves.

## Checks

| Claim | Where |
|---|---|
| A copy with rivals never changes a pin, uses a queue or writes shared memory | `formal/core_props.svh`, proved for any program and any length of run, with all 14 slots |
| A wrong copy goes on a clock where its claim fails | `formal/core_props.svh` |
| An event fires on its clock or sets `late` | `formal/thread_props.svh` |
| A ready thread waits for at most 13 others, is ready again 3 clocks after its turn unless its instruction has to wait, and a fork ends within 17 clocks | `formal/core_props.svh`, proved for any program, with all 14 slots |
| A request of a host reaches our core right and once, and each answer bit is there before a next rise of sck | `formal/host_props.svh`, proved for frames of any length, cut at any bit, with a rise of sck on each fourth clock or on each third |
| Our core takes a host's request for memory within 3 clocks and one for a register within 7, and answers 2 and 4 clocks after this, which our proof of `src/host.v` takes for granted | `formal/core_props.svh`, proved for any program and any host, with 4 slots |
| A host asks for memory at most once in 36 clocks | `formal/apart.sby`, proved for frames of any length with a rise of sck on each fourth clock, and [a trace](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53303949780) shows two requests exactly 36 clocks apart |
| Proofs notice bugs | `formal/plant.py` plants 101 bugs, one at a time, 10 of these only in slot 13 and 22 in our host port, and [run 53283485300](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53283485300) catches each |
| Tests notice bugs | `test/mutants.py` changes one symbol of our source at a time, 1,902 in all, and a test or a proof catches each one which matters |
| Hardware matches docs/isa.md | `test/` |
| Random programs match a separate model on every clock, also beside a busy host | `test/test_fuzz.py`, `test/test_loose.py` |
| Results which hold at any pace hold on our chip | `test/compare.py` plays each random program on a model at five paces of our pipeline too, and wherever these five agree our Verilog has to agree |
| A guess changes no answer | `test/test_oracle.py` plays a chip which guesses and one told its answer. No pin moves before one guess is left, and from two clocks later on both send equal levels |
| A host's words arrive beside 14 busy threads, whatever its last frame was | `test/test_host_random.py` |
| No burst starts later than our count for its program says, alone or beside any 13 others | `tools/pace.py` counts each path of a program, and `test/watch.v` notes each start in our tests for `test/paced.py` |
| Finished gates equal this source for any input from any state | `formal/equal.py` |
| Our chip written a second time, in Hardcaml, equals this source and finished gates | `formal/twin.py`, [hardcaml.md](hardcaml.md) |
| Finished gates pass our tests too | 751 tests of 129 files in [run 52546938012](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52546938012) with 42 skipped, 67 tests of 3 files in [run 52624485374](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52624485374) with 2 skipped, and none failed. Programs which changed after these runs, and new tests, ran there too, last in [run 52805761003](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52805761003) and [run 52821608361](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52821608361). `test_busy` failed in the first of these two, since our host read memory which nobody had written, and passed in the second, where our test writes these words first. In all 894 different tests passed there, which `test/passed.py` counts from logs of ten runs. 12 more files read names inside our source or name unknown devices for hours, and ran on our source only |
| Finished gates keep their answers with delays of our layout | `test/test_delays.py`, and other tests with `CORNER` set |
| Each signal wire over a memory touches one of its pins and no other wire | `.github/stripes.py` |
| Protocols work at their rates | `docs/protocols.md` names a test for each |
| Outside decoders read each protocol as we do | `test/referee.py`, [catalogue.md](catalogue.md) |

A proof which reads a signal of our chip also passes for a chip where this signal is wrong. Our first proofs took rivals from `solo` and `act`, and passed for two chips we had broken on purpose, one where a copy with rivals drives pins in run 52519905503, and one where a last wrong guess keeps a pending pin change in run 52520528716. A third gap came up once all 14 slots were in place, where rules on turns began with our chip's own list of ready threads, so a chip passed which never gives slot 13 a turn. Now `formal/core_props.svh` counts rivals, copies, ready and blocked threads on its own, and `formal/plant.py` holds all three bugs. [mistakes.md](mistakes.md) lists more mistakes which had passed our tests.

`test/mutants.py` changes each operator, constant, condition and assignment of our source once, 1,902 changes in all, and [faults.csv](faults.csv) says how each one ended. One builds no chip, 16 change nothing for any input from any state, which `formal/alike.py` proves, and 139 only change registers while nobody can read these, which `formal/unused.py` proves. [Run 52772851355](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52772851355) catches all 1,746 others, 1,705 with a test and 41 with a proof.

`formal/port.py` runs our proof of `src/host.v` once for each of 187 such changes in this file, and [run 53162059383](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53162059383) catches 170. 4 others build no chip, and 13 change only what registers hold after a reset. Nobody can read 11 of these 13, and `test/test_reset.py` notices 2.

## Gates with delays

Our layout tool writes down how long each gate and each wire takes, for slow, typical and fast silicon. `test/delays.py` puts these delays into our finished gates, and tests then run on gates which answer as late as real ones would.

A simulator may leave out a delay in silence, so `test/test_delays.py` adds up delays from our clock to each output pin and compares them with times measured on 14 pins. All 1,840 edges agree at each corner.

| Finished gates of run 52412428710 | slow, 1.08 V, 125 C | typical, 1.20 V, 25 C | fast, 1.32 V, -40 C |
|---|---|---|---|
| Clock edge to a new level on a pin | 2.5 to 3.7 ns | 1.6 to 2.3 ns | 1.0 to 1.5 ns |
| Edge on a pin to an answer on a pin | 34.1 to 50.8 ns | 33.8 to 50.5 ns | 34.1 to 49.9 ns |
| `flash_plain`, 9F, 05, 03, 0B | 2.84, 2.52, 4.02, 2.84 MHz | same | same |
| `flash_early`, 9F, 05, 03, 0B | 7.21, 7.21, 4.02, 6.41 MHz | same | same |
| `flash_guess`, 9F, 05, 03, 0B | 11.49, 11.49, 5.71, 18.31 MHz | same | same |
| Longest delay of one gate | 6.5 ns | 3.9 ns | 2.4 ns |

Host access, a UART and all flash limits passed at all three corners. At our slow one 76 more tests passed, 41 of `test_spi`, `test_i2c`, `test_jtag`, `test_swd`, `test_ps2` and `test_can` in run 52455244598, 17 of `test_usb` and `test_mil1553` in run 52463186176, and all 18 of `test_eth`, 4 in run 52897653879, 3 in run 52897649621, 2 in run 52897657033, 2 in run 52897668773, 2 in run 52906487581, 1 in run 52897664450, 1 in run 52897660351, 1 in run 52906481248, 1 in run 52906494007 and 1 in run 52906499998. So 95 tests pass at our slow corner, 19 of these at all three. A USB host accepts our keyboard there, and an Ethernet peer gets its ping back.

All 15 UART and SPI rates of `bench/run.py` stay as on our source there, run 52477251367, still with six guesses in our flash. With four guesses our flash keeps 18 MHz for a fast read there and answers after 51 to 67 ns, run 52770946691. Any UART format goes out at 15 Mbaud and comes in at 7.5 Mbaud, and SPI runs at 30 MHz as a controller and answers fast reads at 18 MHz.

```
gh workflow run test.yaml -f sets=test_spi -f layout=52412428710 -f corner=slow
python3 tools/gates.py 52412428710          # names every run of this kind, with go after it starts them all
```

No flash limit differs from our source. An older `flash_guess` with six guesses lost one step of our clock with slow and typical delays, 10.84 MHz in place of 11.49 for 9F and 05, since miso then moved within 3 ns before a rising edge.

What this does not show is setup and hold, which Icarus does not check and timing analysis of our layout does. A gate with several delays between two pins keeps its longest one, or its shortest one for fast silicon, and delays of pads and of Tiny Tapeout's own wires around our tile are not inside.
