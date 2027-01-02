# Protocols nobody planned

A public lottery draws 1,000 wire protocols, and our chip has to play both sides of each. We did this twice in simulation and once [on a real FPGA](board.md#result-of-two-chips-on-a-real-board), and each time our rules were [on GitHub](draws.md) before this lottery number existed.

## Result

| Draw | Compiler | Works | Stopped | Wrong | Planted mistakes noticed |
|---|---|---|---|---|---|
| [first](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52303448048), December 28, 2026 | commit cf1f5d8 | 947 | 50 | 3 | 1,934 of 1,934 |
| [second](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52823148850), December 30, 2026 | commit ca3b25e9 | 962 | 38 | 0 | 1,950 of 1,950 |

Each draw ran once, and [round35220987.csv](round35220987.csv) and [round35286112.csv](round35286112.csv) have a line for each protocol. A stopped one is a protocol where our compiler names a limit in place of a program.

| Code | First draw, works, stopped, wrong | Second draw, works, stopped, wrong |
|---|---|---|
| clocked | 291, 23, 0 | 300, 16, 0 |
| async characters | 157, 3, 1 | 170, 7, 0 |
| pulse width or distance | 139, 5, 0 | 152, 2, 0 |
| Manchester | 109, 6, 2 | 108, 5, 0 |
| plain levels | 94, 4, 0 | 104, 5, 0 |
| biphase | 88, 3, 0 | 69, 3, 0 |
| flips | 69, 6, 0 | 59, 0, 0 |

| Bits a second | First draw, works, stopped, wrong | Second draw, works, stopped, wrong |
|---|---|---|
| 1,000 to 9,999 | 259, 0, 0 | 246, 0, 0 |
| 10,000 to 99,999 | 295, 0, 0 | 291, 0, 0 |
| 100,000 to 999,999 | 268, 2, 1 | 298, 2, 0 |
| 1 to 2 million | 70, 7, 0 | 74, 2, 0 |
| 2 to 3 million | 30, 10, 2 | 32, 12, 0 |
| 3 to 4 million | 25, 31, 0 | 21, 22, 0 |

In our second draw a controller works in 987 protocols and a device in 963, half of all 1,950 programs take 92 words or fewer, and a longest one takes 409 of 512. In our first one these numbers were 981, 950, 94 and 338.

All stops are about timing, and one role still works in 34 of 50 and in 26 of 38 of these protocols.

| First draw | Second draw | Limit |
|---|---|---|
| 28 | 20 | a next bit is due before our program has it ready |
| 7 | 7 | our program is still behind when an answer is due |
| 4 | 6 | a sample stands too close to a level change |
| 4 | 2 | our program falls further behind with each frame |
| 4 | 3 | a long level is counted in whole clocks and ends too far off |
| 2 | 0 | both clocks drift too far apart in a long level |
| 1 | 0 | an answer may come before our program listens |

All three wrong ones of our first draw were faults of our compiler and none of our chip.

| Number | What was wrong |
|---|---|
| 62 and 394 | after a frame with a wrong bit our device plays a pause at normal speed, so its program stays behind and a next answer comes too late |
| 684 | an answer may hold a check alone, and then our controller gives it 3 bits of time where 7 are allowed |

## What this does not show

This is Verilog in a simulator, so no gates, no noise and no real board had a part in these results. One program runs at a time with nothing else on our chip, and each plays 4 to 8 exchanges, so a rare fault may still hide. We wrote this generator, so 962 of 1,000 counts only for choices listed below. We also wrote both our compiler and this model, so a rule which both read in one wrong way would pass.

Commits 5d0fdfa, 9ac0317 and 39538ed changed our compiler after our first result, two of these because of protocols 62, 394 and 684, so 947 holds for commit cf1f5d8 and for no later one. Commit 94d8719 repaired one more fault, which this draw could not find, since our modelled device counted a pause before its answer by a perfect clock. In 15 protocols of our first draw a device with a slowest allowed clock may answer more than one bit after a last allowed one, and about there our controllers stopped listening.

With a later compiler two of our chips speak all 1,000 of our first draw with each other on Verilog source in [run 52657571388](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52657571388), where 947 work, 53 stop at a limit and none is wrong. This draw is no longer blind, so our count for commit cf1f5d8 stays.

After our first result we also started [a draw](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52323931295) from round 35223202 and [a draw for names](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52325998070) from round 35223432. We stopped both on December 28, 2026, 15:57 UTC without reading a result, so neither counts.

## Programs for tight times

We have four draws of 1,000 by now, two above, [one learned by ear](learn.md) and [one on a real board](board.md#result-of-two-chips-on-a-real-board). Our compiler as of December 31, 2026 stops for 180 of all 4,000, each time for lack of time. So now our compiler writes a second kind of program, and only where a simple one is too slow. Our chip stays as made.

| Repair | What such a program does | Gains of 180 |
|---|---|---|
| samples | counts each clock from a sample to a next level change, instead of a share of a bit | 27 |
| characters | mixes two delays within a UART character, where a bit is no whole number of clocks | 9 |
| check | compares a check with `ismatch` while its bits come in, so nothing is left to do after a last one | 14 |
| landing | leaves our tape before a last bit of a request, and an answer starts from pads | 10 |
| stream | sends words of a field as one stream, and loads a next word while one goes out | 8 |
| mark | starts our tape at an end of a frame, before our wire is free | 4 |
| levels | mixes two delays in long levels, so a level of 60 bits ends where it should | 7 |
| pulses | loads a next number beside a last mark, and keeps a loop over bits free of jumps | 15 |
| clocks | behind a clock, prepares constants early and sends words as one stream while a clock waits | 6 |

Each row counts protocols which gained programs for both sides once this repair came on top of all above, 100 of 180 in all. None of our draws is blind for us any more, so 947 and 962 stay our counts for protocols nobody had seen.

### A host which asks at a bad moment

A host may use memory while a program runs, and a turn costs this program one clock if both want memory at once. Two turns come [at least 36 clocks apart](../formal/apart.sby), so a long stretch of a program may meet several. Our compiler counted one turn for a tight program, and let a level of a simple one begin 9 clocks late. Some fast lines have less room, and a clock of another chip waits for nobody.

So we built a worst host. It asks right where our program uses memory, as often as its port can, while each level change of another side strays as far as allowed. Beside this host programs for [10 of 130 protocols](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53305786357) with least room went wrong, and [mistakes.md](mistakes.md) tells why.

Now our compiler counts each turn which fits into a stretch, and each clock a second thread of ours may take. 4 of 100 from above lose a side this way, and 3 others of all 4,000 do too. 22 more have another program for a side, and all others keep each program word for word. So 3,913 of 4,000 have programs for both sides now.

Of 87 which stop, 48 need a next bit before our chip has one ready, 43 of these behind a clock of another chip. In 16 no sample fits between two level changes, in 15 an answer is due before our program has caught up, in 5 a long level would end too far off, and in 3 our program falls behind with each frame.

We then played 804 programs for 416 protocols, each one which had changed and those with least room, and 761 devices with a second thread. Each played [160 times beside this host](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53317166568), 80 of these with level changes as far off as allowed, and none went wrong.

### Distances and practice

How near may a sample stand to a level change? [`margin.py`](../invented/margin.py) measures this on our Verilog, with programs which have fallen behind and hear from tape.

| Speed of our tape | Clocks before a sample | Clocks after a sample |
|---|---|---|
| 1 | 1 | 1 |
| 2 | 1 | 3 |
| 4 | 1 | 5 |
| 8 | 1 | 9 |

At each speed 4,000 plays of 96 bits went well, for each of our three ways to hear one. With one clock less after a sample [4 to 333 of 4,000](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53259097293) went wrong at speeds 2, 4 and 8.

Tight programs had practice of their own, on all 180 from above and on two new seeds each time. `--tight` leaves out each protocol a simple program can speak. With `--worst`, for one seed of two, each level change strays as far as allowed. Each wrong play led to a repair.

| Practice with | Protocols | Works | Stopped | Wrong |
|---|---|---|---|---|
| [three repairs](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53158832895) | 1,853 | 380 | 1,396 | 77 |
| [seven repairs and measured distances](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53179499396) | 2,496 | 1,138 | 1,345 | 13 |
| [a host's turn counted too](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53238653706) | 2,416 | 1,078 | 1,333 | 5 |
| [eight repairs](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53248465556) | 2,403 | 1,251 | 1,152 | 0 |
| [all nine](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53250802517) | 2,415 | 1,240 | 1,175 | 0 |

This last run also played each protocol of two more new seeds, and our compiler as of December 31, 2026 got all of these too.

| New seeds | Protocols | Works, before and now | Stopped, before and now | Wrong, before and now |
|---|---|---|---|---|
| any rate | 2,000 | 1,879, 1,940 | 121, 60 | 0, 0 |
| 400,000 bits a second or more | 8,886 | 7,507, 8,201 | 1,378, 685 | 1, 0 |

No protocol which worked before stops or goes wrong now. Our older compiler got one of these protocols wrong, and our new one names a limit there, see [mistakes.md](mistakes.md). On all new seeds of this run [5 controllers](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53289634440) have no program any more, since a turn of our host could make a bit late there, and for none of these 5 protocols had our older compiler a program for a device.

[`faults.py`](../invented/faults.py) plants 33 faults in our compiler, one at a time, and each makes an old example [go wrong](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53347077003). A worst host plays beside six of these.

Our learner could gain from this too. We drew 130 languages from a new seed where our older compiler stops. [In simulation](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53256173174) our chip heard all 130 and spoke 121 on both sides and 6 on one side, and our learner gave up on 3. But with edges as real pins give them [27 of 287 such languages](learn.md#only-simple-programs) lost a side or both, so a learned language keeps simple programs.

Two of our chips also spoke [313 tight protocols](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53281420365) with each other, all 100 from above and 213 of a new seed, with clocks as far apart as allowed. Each message came through, and each level changed where [our page](https://asic2027.netlify.app/lab.html#view=invent) draws it. A chip which learned a language by ear on our page keeps simple programs, since [20 of 313](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53279315064) lost a message or were learned wrongly with tight ones.

All of this ran on our Verilog, and no tight program has met a real board yet.

Real pins ask for one clock more. On our boards an edge which passed a pin came [up to a clock early or late](board.md#result-on-a-real-board), and our compiler does not count this. So we moved each edge up to one clock on top of all strays, and played 2,231 fast protocols once. [22 of 552 tight programs and 4 of 3,509 simple ones](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53334188852) went wrong, all at 2,400,000 bits a second or more.

```
sh invented/build.sh
python3 invented/run.py play mine 3000 --fast --tight --worst --out part.json
python3 invented/run.py table part.json
python3 invented/faults.py                        # plants each fault
python3 invented/margin.py                        # how near a sample may stand
```

## Rules of our fifth draw

Tight programs and our final chip came after all four draws, so no draw tells how well both do together. We wrote these rules before anybody chose a round, and this draw has not begun.

| Part | Frozen at |
|---|---|
| Chip | `src` of one commit, not chosen yet |
| Assembler and compiler | `tools` of this same commit |
| Generator, model and judge | `invented` of this same commit |
| Lottery | [drand](https://drand.love) quicknet, a round not chosen yet |

A person types a commit and a round into [final.yaml](../.github/workflows/final.yaml). It prints both, and it refuses a round due in less than 10 minutes or in more than 5 hours. So a public run names both before this lottery number exists, and then draws 1,000 protocols from this number.

All rules of our second draw hold again, with three changes.

- Each protocol plays twice and has to pass both times, with other random words in a second play
- In this second play each level change strays as far as allowed, and a host takes a turn at our chip's memory every 36 clocks, as often as its port can, right where our program has to wait for it. Half of all protocols get words with most level changes there, since our tape needs time for each
- This draw runs once. A part plays again only if GitHub loses its machine, with same commit and same round, and we say so here

Our Verilog plays in a simulator here as before, so no real pin moves an edge, and [real pins ask for one clock more](#distances-and-practice).

We publish its first result here, whatever comes out.

| Commit | Round | Works | Stopped | Wrong | Planted mistakes noticed |
|---|---|---|---|---|---|
| not chosen yet | not chosen yet | not run yet | | | |

## Rules of our second draw

We repaired our compiler after our first result, so 947 said nothing about our newest one. These rules were in [our repo](https://github.com/HHS-EC-Demons/asic2027/commit/a7b95a93) 49 minutes before their lottery number existed.

| Part | Frozen at |
|---|---|
| Chip | `src` at commit 6501428 |
| Assembler and compiler | `tools` at commit ca3b25e9 |
| Generator, model and judge | `invented` at commit ea259e46 |
| Lottery | drand quicknet, round 35286112, due December 30, 2026, 20:15:00 UTC |

All rules of our first draw hold again, with two changes.

- Good exchanges send fewest words, most words, fewest again and then a random number, since a short frame right behind long ones had found a fault of our compiler
- A planted mistake has to change a level on our wires, since two in our practice changed none

Since our first draw we practiced on seeds of our own. Protocols which went wrong there led to four repairs of our compiler and two of our judge, see [mistakes.md](mistakes.md). Two more repairs of our compiler came after our second draw from [real boards](board.md#practice-on-real-boards), where our chip had learned languages with odd rates and lengths by ear, so both draws count for their own commits only.

| Practice | Protocols | Works | Stopped | Wrong |
|---|---|---|---|---|
| [1,000 of any rate](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52688176039) | 1,000 | 953 | 47 | 0 |
| [1,000 of any rate and 60 draws of fast ones](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52737888499) | 18,952 | 16,004 | 2,946 | 2 |
| [1,000 of any rate and 30 draws of fast ones](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52749360315) | 10,016 | 8,545 | 1,469 | 2 |
| [1,000 of any rate and 30 draws of fast ones](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52794058539), with a compiler and a judge as in our second draw | 9,764 | 8,308 | 1,456 | 0 |
| [2,000 of any rate and 22 rare ones](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52990681989) after both repairs from real boards | 2,022 | 1,918 | 104 | 0 |

A fast one has 400,000 bits a second or more, where our program has least time.

## Rules of our first draw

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

## A name for each

`tools/which.py` writes programs which name an unknown protocol, as told in [describe.md](describe.md). No draw has tested this, and we have only [practice](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52312470171) on a seed of our own with commit fb79fbd, which we stopped early.

| Protocols | What happened |
|---|---|
| 34 | right name, 2 of these only in a second pass through all 144 programs |
| 27 | no guess, since `which.py` names a limit |
| 39 | not ended |

Of 10 more which no program knew 4 ended, and none of these got a name.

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
git checkout d89f1ffb                             # as our second draw ran, and dcf814d as our first one
sh invented/build.sh
python3 invented/run.py play round35286112 1000 --out part.json
python3 invented/run.py table part.json
python3 invented/draw.py mine 0 5                 # prints 5 protocols from a seed of yours
```
