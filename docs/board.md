# FPGA bench

`board/` builds our unchanged chip with all 14 slots for three FPGA boards. One file per board holds a bitstream, our programs and a script, which loads this chip, runs up to 36 physical checks, saves a raw log, draws recorded levels with decoded bytes and prints one table. Four lamps on each board show every name and digit in binary, highest bit left on an Acorn, with 1 to 9 for `uart`, `spi`, `i2c`, `usb`, `ethernet`, `jtag`, `swd`, `ps2` and `can`, or 0 for no name, and with 10 for a drawing which is no digit and 15 for no answer.

Our chip ran on hardware eight times from December 29, 2026 to January 1, 2027, at 60 MHz on five public Acorn boards. [Our eighth run](#result-of-our-eighth-run) passed all 30 checks whose parts are there, and 8 more had no part. There OpenOCD, a stock debugger, filled memory behind our chip and read this memory back over two real wires, Linux and our chip each named 40 of 40 infrared codes of the other, and Linux' own drivers sent colours to our chip and counted turns of a knob which our chip played. [Causes](#runs-on-hardware) of all misses in earlier runs are known. In each of our last four runs our chip heard [8,640 hidden devices](#hidden-devices-on-a-real-fpga), drawn by a public lottery, and with all wires inside this FPGA all 8,640 answers equal our simulation in name, wires, rate and every word. On December 31 three of these boards also [learned 946 of 1,000 languages](#result-of-this-draw) by listening alone, drawn by a public lottery after everything was frozen, and our learner crashed on one. Line 1 of each raw log says HARDWARE or SIMULATION. Before a simulation starts, [`readback.py`](../board/sim/readback.py) turns each finished bitstream back into a circuit, bit by bit with [prjxray's database](https://github.com/openXC7/prjxray-db), so our checks run on exactly those bits a board gets.

![14 drawings as a real board got these over a serial wire in our third run, each above a camera picture of four lamps and an answer of our chip, all 14 right](bench/digits_20261229_140135.svg)

Our chip on a real board named these 14 drawings. Our script showed each answer on four lamps, and a public camera of [fpgas.online](https://welland.fpgas.online/fpgas/) filmed these lamps. All 85 numbers in its pictures equal our [raw log](bench/bench_acorn_20261229_140135.log), and [a table](bench/lamps_20261229_140135.csv) holds how bright each lamp was in each picture.

```mermaid
flowchart LR
  pc[laptop or Raspberry Pi, bench.py] <-->|serial line| bridge[bridge, bench.v]
  subgraph FPGA
    bridge <-->|host SPI| chip[our chip, 14 slots]
    bridge -->|levels to play, recorder| wires[any wire on any pin]
    chip <--> wires
  end
  wires <--> parts[flash, Ethernet part, USB cable, jumper wires]
  wires <-->|GPIO| pc
```

![Levels of our chip on a real Acorn in our third run, three times by a recorder inside this FPGA and once by a Raspberry Pi, with bytes decoded from these levels](bench/bench_acorn_20261229_140135.svg)

| Board | FPGA | Our clock | Highest clock in its timing report | LUTs used | Set bits read back, all with a known meaning | Free wires |
|---|---|---|---|---|---|---|
| Acorn CLE-215+ | xc7a200t | 60 MHz | 68.8 MHz | 17,898 of 134,600 | 912,779 | 2 and a serial line, all to a Raspberry Pi 5 |
| Acorn CLE-215+ with [two of our chips](#two-of-our-chips-in-one-fpga) | xc7a200t | 60 and 59.649 MHz | 60.15 and 61.83 MHz | 32,378 of 134,600 | 1,664,732 | a serial line, wires between both chips stay inside |
| Arty A7-35T | xc7a35t | 30 MHz | 42.8 MHz | 18,650 of 20,800 | 990,603 | 32, of which 24 go to a Raspberry Pi |
| Basys 3 | xc7a35t | 30 MHz | 42.3 MHz | 18,455 of 20,800 | 964,755 | 32 |

Our chip is made for 60 MHz, but an Arty and a Basys 3 run at half of this clock, so programs with fixed times get halved constants there, and `played` sends each protocol at half speed.

All 136 pins in our pin lists match lists by [Digilent](https://github.com/Digilent/digilent-xdc) and [LiteX](https://github.com/litex-hub/litex-boards/blob/master/litex_boards/platforms/sqrl_acorn.py).

[`placer.sh`](../board/placer.sh) builds our placer, nextpnr, with an [unmerged change](https://github.com/openXC7/nextpnr/pull/336) on top, which adds hold time to paths between two clock regions with a target of 0.7 ns, because [a report](https://github.com/openXC7/nextpnr/issues/346) describes bitstreams of an October version which met timing and still failed on a board. openXC7's measurements show 0.5 ns to a flip-flop and 0.67 ns to a memory as enough, so [`pick.py`](../board/pick.py) keeps one of four placements per board, first by fewest paths under these needs, then by 0.7 ns on every path, and then by clock. By nextpnr's count, least hold time left is 0.30 ns inside a region and 0.71 ns between regions over all three boards.

## Run on a public board

[fpgas.online](https://docs.fpgas.online/en/latest/) lends boards for free, with no account and no booking. Its site [welland](https://welland.fpgas.online/fpgas/) lists five Acorn cards, and [ps1](https://ps1.fpgas.online/fpgas/) lists Arty boards.

| Step | What to do | Minutes |
|---|---|---|
| 1 | Get `bench_acorn` for welland from [run 52757977976](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52757977976) or `bench_arty` for ps1 from [run 52480414499](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52480414499), which needs a GitHub login, and unzip this artifact | 1 |
| 2 | Open a board nobody else uses, press upload and choose `bench_acorn.pyz` or `bench_arty.pyz` | 1 |
| 3 | Type one line from below in its terminal, and read a table at its end | 16 on an Acorn, 3 on an Arty |
| 4 | Copy a raw log to your own computer with one more line, where port and password stand under Accessing directly on a board page | 1 |
| 5 | Type `python3 bench_acorn.pyz --look`, and press reset only after `look free`, which cuts power and brings a board back as before | 0 |

```
cd Uploads && python3 bench_acorn.pyz
```

```
scp -P PORT pi@welland.fpgas.online:'Uploads/bench_*.log' .
```

Minutes are estimates, since an Acorn alone needs 90 s to take a bitstream.

| Rule of this bench | Source |
|---|---|
| Terminals are shared and public, so never type a password or a token there | [terminal](https://docs.fpgas.online/en/latest/user/shared-terminal.html) |
| Take another board while somebody works on this one | [terminal](https://docs.fpgas.online/en/latest/user/shared-terminal.html) |
| Load memory of an FPGA and never its flash | [Arty](https://docs.fpgas.online/en/latest/user/boards/arty-a7/load.html) |
| Take an Acorn off its PCIe bus before a load, or its host restarts | [Acorn](https://docs.fpgas.online/en/latest/user/boards/acorn/load.html) |
| A reset takes 1.5 to 3 minutes, ends every terminal of this board and deletes all files | [reset](https://docs.fpgas.online/en/latest/user/boards/reset.html) |

Our script follows both load rules. Before this script moves a wire, and again before each load and each check, [`look.py`](../board/look.py) searches programs, logins, open wires, overlays and new files of other visitors, and our script stops with a reason if somebody works there or did so in last 30 minutes. All terminals there are public, so this reason holds no address, no words and no file name of a visitor. On a Raspberry Pi of your own add `--share`, which turns this search off. After an end, a signal or a time limit our script gives all wires, buses and overlays back.

## Run on a desk

A Basys 3 or an Arty needs only a USB cable, Python 3, [openFPGALoader](https://github.com/trabucayre/openFPGALoader) and `bench_basys3` or `bench_arty` from [run 52480414499](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52480414499).

```
python3 bench_basys3.pyz
```

A check without its wires is skipped, so each wire here is optional.

| Check | Basys 3 | Arty |
|---|---|---|
| `loop` | one jumper from JA1 to JB1 | one jumper from JA1 to JB1 |
| `usb`, green wire of a cut USB cable | JXADC1 | JD1 |
| `usb`, white wire | JXADC2, and 1.5 kΩ from there to JXADC3 | JD2, and 1.5 kΩ from there to JD3 |
| `usb`, black wire | JXADC5 | JD5 |
| `ps2` | a USB keyboard in its socket | none |

Leave red of this USB cable open, since a board has its own power.

To name an unknown device, join its ground to JA5 and up to four wires to JA1, JA2, JA3 and JA4, all at 3.3 V.

```
python3 bench_basys3.pyz --name
```

This names all protocols of [`nine`](protocols.md) except USB and Ethernet, which need 60 MHz, and top speeds are half of those listed there.

To find parts which never speak first, such as a debug port, a flash or an I2C sensor, join ground of a 3.3 V board to JA5 and up to eight of its other wires to JA1 to JA4 and JA7 to JA10, each through a resistor of 1 kΩ.

```
python3 bench_basys3.pyz --find
```

[`probe`](protocols.md) drives these wires in all orders, so take only a board which may break. In `silent` a model of a flash heard only commands 9F, 00 and FF during this search, and none of these writes.

## Checks

`--list` prints a fixed rule for each check, and a failed check stays in its raw log. Simulated results come from circuits read back from our bitstreams, first from an Acorn at 60 MHz in [run 52525283846](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52525283846), whose bitstream equals our one on hardware, and else from an Arty or a Basys 3 at 30 MHz in [run 52480414499](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52480414499), where flash, Ethernet part, Raspberry Pi and laptop are models.

| Check | What a pass means | Result on a read back circuit | Result of our eighth run on an Acorn |
|---|---|---|---|
| `who` | our bitstream runs, with 14 slots and a commit of its own source | 14 slots | 14 slots at 60 MHz, commit 356d6831 |
| `clock` | our clock generator makes its rate within 1% | 1.0000 s | 1.0000 s |
| `memory` | all 1,535 words of our memories keep random bits | 0 words wrong | 0 words wrong |
| `wires` | each wire ends where its bench says | 24 pins and 21 GPIO follow, JC1 and JC2 crossed | 2 pins and 2 GPIO follow |
| `loop` | `uart_tx` and `uart_rx` talk over a real wire | 0 bytes wrong, over a wire from JA1 to JB1 | 0 bytes wrong, over one pin of this board, no wire found |
| `edges` | edges of `uart_tx` and `spi_ctrl` leave on their exact clocks, by a recorder inside this FPGA | 92 serial and 256 SPI edges, none off | 100 serial and 256 SPI edges, none off |
| `pads` | a pin of this FPGA delays rises and falls by at most 1 clock against each other | rises 1 clock apart, falls 0 clocks apart | rises 1 clock apart, falls 0 clocks apart |
| `reply` | `flash_guess` answers a status command in at most 7 clocks at 60 MHz, where `flash_plain` takes 24 | 5 clocks or 83 ns, flash_plain 24 clocks or 400 ns, in [run 52744994669](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52744994669) | 5 clocks or 83 ns, flash_plain 24 clocks or 400 ns |
| `serial` | a serial chip with a clock of its own swaps bytes with our chip at 6 rates up to 921,600 baud | 0 bytes wrong | 0 bytes wrong |
| `formats` | 7 and 8 data bits, both parities and 2 stop bits work with this serial chip | 5 formats, 0 bytes wrong | 5 formats, 0 bytes wrong |
| `rate` | `uart_guess` finds an unknown baud rate of a real sender | 8 of 8 rates right | 8 of 8 rates right |
| `flash` | `spi_ctrl` reads id and data of a real flash | spansion, id 010219, 64 bytes read | spansion, id 010219, 64 bytes read |
| `silent` | `probe` finds a real flash which never speaks first, on wires in random order, and names each wire | spansion flash found 1 of 1 times, id 010219 | spansion flash found 4 of 4 times, id 010219 |
| `phy` | `mdio_ctrl` reads both ids of a real Ethernet part | address 1, id 2000 5c90 | no such part |
| `usb` | a laptop takes `usb_kbd` for a keyboard, and turns its light on and off | found, light went on and off | no such part |
| `ps2` | `ps2_host` talks with a real keyboard | echo right, 4 light commands taken | no such part |
| `i2c` | `i2c_regs` answers an I2C controller of a Raspberry Pi | 0 of 10 wrong at 100 kHz | 0 of 100 wrong at 100 kHz, 17 pulses of at most 50 ns had no effect |
| `eeprom` | `i2c_eeprom` keeps an image which a Raspberry Pi writes in pages | 24 bytes equal, busy 5 times | 256 bytes equal, busy 190 times, 10 pulses of at most 50 ns had no effect |
| `spi` | `spi_regs` answers an SPI controller of a Raspberry Pi | 0 of 8 frames wrong | no such wires |
| `flash-copy` | `flash_guess`, still with six guesses, works as a flash of a Raspberry Pi | id 010215, 32 bytes equal by two read commands | no such wires |
| `jtag` | OpenOCD, a stock debugger, finds `jtag_tap` | id 0x4ba09477 | no such wires |
| `names` | `identify` names unknown senders with wires and rate | uart 8 of 8, spi 4 of 4, i2c 4 of 4 | uart 8 of 8, i2c 8 of 8 |
| `nine` | `nine` names real talk of a serial chip, a flash and a Raspberry Pi on wires in random order, and tells each word | serial 3 of 3, slow serial 1 of 1, flash 2 of 2, Raspberry Pi 1 of 1 | serial 12 of 12, slow serial 3 of 3, flash 4 of 4 |
| `played` | `nine` names all nine contest protocols, whose levels this FPGA plays on its own pins | 36 of 36 senders of 9 protocols | can 4 of 4, ethernet 4 of 4, i2c 4 of 4, jtag 4 of 4, ps2 4 of 4, spi 4 of 4, swd 4 of 4, uart 4 of 4, usb 4 of 4 |
| `listen` | `identify` names and reads talk between a Raspberry Pi and a real flash | flash id 012018, 16 bytes heard right | no such wires |
| `digits` | `number` names drawn digits which arrive by serial line | 14 of 14 right | drawings 14 of 14 |
| `capture` | a Raspberry Pi decodes bytes of our chip from edges on a wire | 32 bytes decoded, a serial bit takes 104.167 us | 48 bytes decoded, a serial bit takes 104.198 us |
| `swd` | OpenOCD finds `swd_mem` over two wires, fills its memory and reads all back | id 0x2ba01477, 32 bytes, none wrong, in [run 52706516143](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52706516143) | id 0x2ba01477, 224 bytes written and read with none wrong, clock near 845 kHz |
| `linux-eeprom` | Linux driver `at24` takes `i2c_eeprom` for a 24c02 and writes 32 bytes | not simulated | 32 bytes equal, 4 pulses of at most 50 ns had no effect |
| `linux-1wire` | Linux driver `w1_therm` reads 21.5 degrees from `ds18b20` | not simulated | 28-0000b4c5d6e7, 21.5 degrees 3 times, 9 pulses of at most 50 ns had no effect |
| `linux-dht` | Linux driver `dht11` reads 21.5 degrees from `dht22_sensor` | not simulated | 21.5 degrees, 45.3 percent |
| `linux-remote` | Linux names codes of four infrared remotes, and our four receivers name codes Linux sends | not simulated here, but [beside another Linux](partners.md) | 40 of 40 codes named by Linux and 40 of 40 by our receivers, 10 for each remote both ways |
| `linux-lights` | `ws2812_rx` hears colours for 5 lights from a Linux driver | not simulated | pictures 10 of 10 |
| `linux-knob` | Linux driver `rotary-encoder` counts turns which `encoder` plays | not simulated | turns 10 of 10 |
| `lottery` | `nine` gives same answers as in simulation for [thousands of hidden devices](#hidden-devices-on-a-real-fpga) | 27 of 27 answers equal | 8,634 of 8,640 answers equal, 7,698 right, 941 without a name, 1 wrong, 1,529 a minute, pins 01/01, 6 of 6 different ones where both real pins move at once |
| `lottery-inside` | same devices with all four wires inside this FPGA, where no pad adds a delay | in simulation 27 of 27 equal | 8,640 of 8,640 answers equal, 7,749 right, 890 without a name, 1 wrong, 1,541 a minute, pins 11/11 |
| `pair` | two of our chips inside one FPGA speak [1,000 protocols of a lottery](#two-of-our-chips-in-one-fpga) with each other | needs another bitstream | needs another bitstream, and [951 of 1,000](#result-of-two-chips-on-a-real-board) new ones work there |
| `learn` | our chip hears two strangers speak [languages of a public lottery](#languages-our-chip-learns-by-ear), a program writes each down, and our chip then takes both sides | not played yet | 103 of 112 languages of practice learned and spoken on both sides, 9 stop at a limit of our compiler |

A check without its part is skipped. So `phy` needs an Arty, `ps2` a Basys 3, `usb` one of both, `i2c`, `eeprom`, `capture`, `swd` and all checks with a name from `linux-` a Raspberry Pi on our wires, and `spi`, `flash-copy`, `jtag` and `listen` an Arty at ps1.

### Rules of our sixth run

We pushed these rules before this run, to publish its log whatever comes out. Our bitstream stayed as before. `flash_guess` now has [four guesses](architecture.md#gain-from-guessing) in place of six, and four checks are new, where Linux and OpenOCD of this board's Raspberry Pi are partners which other people wrote.

| Check | Rule |
|---|---|
| `reply` | as before, so a first answer bit comes at most 7 clocks after a last clock edge and in half of `flash_plain`'s time or less |
| `swd` | OpenOCD finds `swd_mem` by id 0x2ba01477, switches its power on, fills 224 bytes with random words and reads all back, none wrong |
| `linux-remote` | Linux names 40 random codes of four remotes which our chip plays, NEC, RC5, RC6 and Sony, and our four receivers at once name 40 random codes which Linux sends, none wrong and none twice |
| `linux-lights` | Linux sends 10 random pictures for 5 lights, and `ws2812_rx` hears each byte |
| `linux-knob` | Linux counts each step of 10 random turns both ways |

A new check is skipped only if this Linux or this OpenOCD has no driver for these wires.

### Result of our sixth run

This run used the board of our fourth one, and [its raw log](bench/bench_acorn_20261230_124748.log) has each code, picture and word.

| Check | Result |
|---|---|
| `reply` | passed with a first answer bit after 5 clocks or 83 ns, where six guesses took 6 clocks or 100 ns in our fifth run |
| `swd` | passed with OpenOCD 0.12.0+dev-01994-g6cd330fa, which found id 0x2ba01477 and read back all 224 bytes as written |
| `linux-remote` | passed, since Linux named 40 of 40 codes of our chip and our four receivers named 40 of 40 codes of Linux |
| `linux-lights` | failed with 0 of 10 pictures equal. All 150 bytes of these pictures are in our log and right, but each came three words later than our script compared |
| `linux-knob` | failed, since our script stopped at a first turn |

Linux darkens all lights as this driver loads, and once more after a new brightness. These two dark pictures hold 32 words, and a queue of our chip holds 16, so our receiver stood still until our script read this queue, and three words of a dark picture stayed in front of our first one. For a knob Linux gives events of 16 bytes to a program of 32 bits, while our script wanted 24.

We had played neither check beside a model of its driver before this run. Now [`drivers.py`](../board/sim/drivers.py) holds both models, written after sources of Linux 6.12, and there our older script fails with equal messages while our repaired one passes.

### Rules of our seventh run

We pushed these rules before this run, to publish its log whatever comes out. All rules, all programs and our bitstream stayed as in our sixth run, and only three places of our script changed.

| Place | Change |
|---|---|
| `linux-lights` | empties our chip's queue until nothing comes for 0.3 s before a first picture, and wants no further word for 0.1 s after each picture |
| `linux-knob` | takes a size of Linux' events from its own Python, and reads events while a knob turns |
| start of our log | says whether this Python has 32 or 64 bits |

### Result of our seventh run

This run used the board of our fifth one, and [its raw log](bench/bench_acorn_20261230_141741.log) has each picture, turn, code and word. All 29 checks whose parts are there passed.

| Check | Result |
|---|---|
| `linux-lights` | passed with all 10 pictures equal, 15 bytes in each |
| `linux-knob` | passed, since Linux counted each of 10 turns just as our chip had played this turn, 4 to 57 steps long and both ways |
| `swd`, `linux-remote` | passed as in our sixth run, here on another board |
| `lottery-inside` | passed with 8,640 of 8,640 answers equal |
| `lottery` | passed with 8,625 of 8,640 answers equal over two real pins, and all 15 others belong to devices whose two real pins move at one clock |

### Rules of our eighth run

We push these rules before this run, to publish its log whatever comes out. Our bitstream stays as in our seventh run, and our programs, answers and script are newer.

| Part | Rule |
|---|---|
| File | `bench_acorn.pyz` of 840,858 bytes, with sha256 `630a6dea085d6322f728cdf1417c51b547fe87cf3819f66910c705c809fc441a`. Each file inside equals one of [run 53122806347](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53122806347) and of commit 3256c0ee |
| `nine` and `played` | load `programs/nine.s` of commit 58235dbc, where our seven runs loaded adecd80 |
| `lottery` and `lottery-inside` | count against new answers of this program in [lottery.csv](../board/lottery.csv), 8,640 each, and only devices whose two real pins move at one clock may differ |
| `learn` | is new in a whole run, and plays our [languages of practice](#practice-on-real-boards) for 8 minutes |
| Board | whichever of acorn-willow, acorn-sycamore, acorn-holly and acorn-olive is free |
| Tries | a first run which loads our chip counts |

### Result of our eighth run

This run used acorn-olive, a board none of our seven runs had, on January 1, 2027 at 11:30 UTC, and [its raw log](bench/bench_acorn_20270101_113044.log) has each answer. All 30 checks whose parts are there passed in 25 minutes.

| Check | Result |
|---|---|
| `nine` | passed, since our repaired program named 19 of 19 real senders and lost no byte after a name |
| `played` | passed with 36 of 36 senders of nine protocols |
| `lottery-inside` | passed with 8,640 of 8,640 new answers equal |
| `lottery` | passed with 8,634 of 8,640 new answers equal over two real pins, and all 6 others belong to devices whose two real pins move at one clock |
| `learn` | passed, since our chip and our learner learned 103 of 112 languages of practice, and 9 stop at a limit of our compiler |

## Hidden devices on a real FPGA

`lottery` plays devices of our [larger blind test](signals.md#larger-blind-test) into our chip on a real FPGA, and compares each answer with a simulation of equal levels and equal delays. We fixed these rules before any run of this check on hardware.

| Part | Fixed before |
|---|---|
| Devices | 8,640 rows of [blind_lottery.csv](signals/blind_lottery.csv), drawn by a public lottery after `programs/nine.s` was final |
| Order | turns of 36 devices, four of each protocol, shuffled by seed of a run |
| End | after 8 minutes, or as many as `--minutes` gives, and always at an end of a turn |
| Levels | a computer beside this board makes levels of each device from its seed, and a device whose levels have another hash than in our simulation is not played and fails this check |
| Pins | two wires of each device pass both real pins of an Acorn and two stay inside its FPGA, as in `played`. Clock and select go first, then data, then free wires, but `ethernet` data stays inside, since half a bit lasts 3 clocks there and a fall comes 1 clock late |
| Delays | a fall took one clock longer than a rise through a real pin of our first Acorn, but only through one of two pins of our second one. So this check first plays 80 falls and 80 rises on all four wires, and our chip's own tape shows how many clocks later each pin gives a rise and a fall. Our simulation played all devices with nine such pairs of delays, and answers count against those of this board, or of our first Acorn if a board has other delays |
| Length | levels end 0.1 ms after a name came in simulation, or after 4,096 changes without a name, since our player holds no more |
| Start | our chip gets a reset before each device while all wires rest at first levels, and `nine.s` starts 194 clocks or 3.2 us before these change, as in our blind test |

| Count | Meaning |
|---|---|
| right | protocol, each wire and polarity are as sent, and a rate is within 3% |
| wrong | any other name |
| no name | none came until 1.3 ms after last levels, also where our player was full too soon for a name |
| equal | name, wires, rate, count of words and a hash of all words are as in simulation with delays of this board |
| different | any other answer, and our log then keeps all of its words |

This check passes only if all answers are equal. A device plays again without a count if our serial line loses bytes of an answer, our log counts how often, and more than 20 times fail this check. First ten devices with a different answer play once more at an end, so our log also has all levels on our bridge and a last 512 changes on our chip's own tape, but only first answers count. `expect.py again` then plays exactly these levels in simulation, which shows whether late edges alone explain a difference.

Our simulation played all 8,640 devices through our bridge, our player and both real pins before any board did. With delays of our first Acorn 7,712 of these get a right name, with those of our second one 7,754, and in our blind test 8,475, where levels reach our chip directly and last 40 ms. This table has delays of our first Acorn, from [run 52513405774](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52513405774).

| Protocol | Devices | Right | No name | Wrong | Right in our blind test |
|---|---|---|---|---|---|
| UART | 960 | 879 | 80 | 1 | 881 |
| SPI | 960 | 543 | 415 | 2 | 922 |
| I2C | 960 | 851 | 109 | 0 | 936 |
| USB | 960 | 960 | 0 | 0 | 960 |
| Ethernet | 960 | 864 | 96 | 0 | 960 |
| JTAG | 960 | 958 | 2 | 0 | 960 |
| SWD | 960 | 756 | 204 | 0 | 955 |
| PS/2 | 960 | 941 | 19 | 0 | 941 |
| CAN | 960 | 960 | 0 | 0 | 960 |
| all | 8,640 | 7,712 | 925 | 3 | 8,475 |

789 of these names differ from those of our blind test, and [run 52553743266](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52553743266) gives a cause for each.

| Cause | Devices |
|---|---|
| our player is full after 4,096 changes, so levels end before a name of our blind test came | 660 |
| a rise passes a real pin one clock sooner than a fall | 120 |
| our bridge reads one word of our chip every 1,803 clocks and our blind test one every 192, while a read can hold each thread for one clock | 7 |
| two changes are closer than 2 clocks, and our player moves these apart | 2 |

Two of three wrong names belong to one SPI sender at 5 MHz, whose name is right with delays of our second Acorn, and our blind test got a third one wrong too, which is a UART. 1,178 devices have another answer with at least one of nine pairs of delays, so our file of answers held 12,131 rows for this program. [A newer one](#answers-of-our-repaired-program) took its place on January 1, 2027.

All 8,640 devices take 5.55 minutes on a serial line at 1 Mbaud, which is 1,558 a minute, and Python on four arm64 cores of [run 52587350059](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52587350059) made levels of 4,939 a minute. A Raspberry Pi 5 then took 5.77 minutes for a whole play on a real board. In [run 52587345907](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52587345907) bytes reach our simulated bridge one after another as on a real serial line, and all 576 answers were equal.

### Result on a real board

Our fifth run played all 8,640 devices twice on December 30, 2026, and [its raw log](bench/bench_acorn_20261230_054236.log) has each answer. With all four wires inside this FPGA all 8,640 answers equal our simulation, each in name, wires, rate, count of words and a hash of all words. Over two real pins 8,638 do, and both others belong to devices whose two real pins move at one clock. Our sixth run did the same on [the board of our fourth one](bench/bench_acorn_20261230_124748.log), with all 8,640 equal inside this FPGA and 8,626 over two real pins, where all 14 others belong to such devices too. In [our seventh run](bench/bench_acorn_20261230_141741.log), on the board of our fifth one, again all 8,640 equal inside this FPGA and 8,625 over two real pins, and all 15 others belong to such devices. [Our eighth run](#result-of-our-eighth-run) did this with our repaired program and its new answers.

| Protocol | Devices | Right | No name | Wrong | Equal over two real pins | Equal with all wires inside |
|---|---|---|---|---|---|---|
| UART | 960 | 879 | 80 | 1 | 960 | 960 |
| SPI | 960 | 543 | 415 | 2 | 960 | 960 |
| I2C | 960 | 851 | 109 | 0 | 960 | 960 |
| USB | 960 | 960 | 0 | 0 | 960 | 960 |
| Ethernet | 960 | 864 | 96 | 0 | 960 | 960 |
| JTAG | 960 | 958 | 2 | 0 | 960 | 960 |
| SWD | 960 | 755 | 205 | 0 | 958 | 960 |
| PS/2 | 960 | 941 | 19 | 0 | 960 | 960 |
| CAN | 960 | 960 | 0 | 0 | 960 | 960 |
| all | 8,640 | 7,711 | 926 | 3 | 8,638 | 8,640 |

This table is of our fifth run, with names over two real pins. With all wires inside, 7,769 devices got a right name, 870 none and 1 a wrong one.

### Why our fourth run failed this check

In our fourth run, on another board, only 8,258 answers were equal. Our script had measured delays while all four wires moved at once, and saw no delay for any edge. A lone fall comes 1 clock late on this board, though, as on our first Acorn. Our simulation with this delay gives 8,616 equal answers, and [this raw log](bench/bench_acorn_20261229_231321.log) has each.

All 24 others belong to devices whose two real pins move at one clock at least once.

| Devices | Number | Equal with delays of a lone edge |
|---|---|---|
| both real pins never move at one clock | 5,969 | 5,969 |
| both real pins move at one clock at least once | 2,671 | 2,647 |

So we counted how late each edge came in 1,342 devices whose levels our log holds.

| Edge | Other real pin rests | Other real pin moves in same direction | Other real pin moves against it |
|---|---|---|---|
| fall on pin 0 | 1 clock late 73,096 times, 0 clocks 47 times | 1 clock late 1,264 times, 0 clocks 3,080 times | 1 clock late 5,810 times |
| fall on pin 1 | 1 clock late 2,819 times | 1 clock late 768 times, 0 clocks 3,577 times | 1 clock late 2,236 times |
| rise on pin 0 | 0 clocks 80,952 times | 0 clocks 150 times | 1 clock late 3 times, 0 clocks 2,235 times |
| rise on pin 1 | 0 clocks 3,210 times | 0 clocks 150 times | 1 clock late 2,262 times, 0 clocks 3,560 times |

Edges in one direction come sooner, and edges against each other come later. This fits two wires side by side which pull on each other, but no probe measured this.

We then played these 24 again behind levels which this board had recorded. 8 answers are equal at once, 12 more once each later fall on pin 1 beside a fall on pin 0 comes on time and not a clock late, and 2 more once our chip hears such a fall on another clock than our recorder, since both have input flip-flops of their own. One stays different in 722 plays, and [this run](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52688090281) reached its limit of 340 minutes before our last one had an answer.

### Rules of our fifth run

We changed these rules after our fourth run, and pushed both before our fifth one.

| Check | Rule |
|---|---|
| `lottery` | measures delays of an edge which comes alone, and counts edges beside another one apart. All answers have to be equal, except for devices whose two real pins move at one clock |
| `lottery-inside` | plays all 8,640 devices again with all four wires inside this FPGA, where no pad and no board wire adds a delay, and all answers have to be equal |

### Answers of our repaired program

Our first seven runs all played `programs/nine.s` of commit adecd80, and we repaired this program twice since, in [round four](signals.md#round-four) and [round five](signals.md#round-five). So [lottery.csv](../board/lottery.csv) now holds 12,234 answers of commit 58235dbc from [run 53099252057](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53099252057), and our eighth run on a board counted against these. With all four wires inside this FPGA all 8,640 answers were equal, and over two real pins 8,634.

This table has delays of our first Acorn, and levels end after 4,096 changes as above. Answers of a9a14c1 come from [run 52996745711](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52996745711).

| Protocol | Devices | Right, adecd80 | Right, a9a14c1 | Right, 58235dbc | No name, 58235dbc | Wrong, 58235dbc |
|---|---|---|---|---|---|---|
| UART | 960 | 879 | 918 | 917 | 42 | 1 |
| SPI | 960 | 543 | 437 | 437 | 523 | 0 |
| I2C | 960 | 851 | 856 | 868 | 92 | 0 |
| USB | 960 | 960 | 960 | 960 | 0 | 0 |
| Ethernet | 960 | 864 | 842 | 848 | 112 | 0 |
| JTAG | 960 | 958 | 948 | 943 | 17 | 0 |
| SWD | 960 | 756 | 816 | 815 | 145 | 0 |
| PS/2 | 960 | 941 | 953 | 953 | 7 | 0 |
| CAN | 960 | 960 | 960 | 960 | 0 | 0 |
| all | 8,640 | 7,712 | 7,690 | 7,701 | 938 | 1 |

From adecd80 to 58235dbc 346 devices gained a right name, 357 lost one and 2 wrong names became none. Both repaired programs name fewer SPI senders within so few changes. A wrong name which stays belongs to one UART in mid traffic, and all three programs call this one I2C.

## Two of our chips in one FPGA

`pair` needs a second bitstream for an Acorn, which holds two of our chips inside one FPGA, and wires between both stay inside. A public lottery drew [1,000 wire protocols](invented.md), [`describe.py`](../tools/describe.py) writes two programs for each, and then one chip is a controller while our other chip is a device. So both roles run at once and at full speed, answers are part of an exchange, and each chip hears a sender with another clock. Nothing is learned here, since both programs come from a known description. We fixed these rules before any run of this check on hardware.

| Part | Fixed before |
|---|---|
| Protocols | all 1,000 of drand's round 35220987 |
| Blind | no more, since three misses of this draw led to repairs of our compiler, so [947 and 962 of 1,000](invented.md#result) in two draws stay our counts for protocols nobody had seen, and this check counts what two chips do on hardware |
| Clocks | 60 MHz for our first chip and 59.649 MHz for our second one, made by two clock generators from one 200 MHz part, so 171 clocks of our first chip last as long as 170 of our second one |
| Bitstream | placement 1 of [run 52598891388](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52598891388) at 60.15 and 61.83 MHz, since no other of 24 placements there and in [run 52620346339](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52620346339) met both clocks |
| Programs | both programs of 623 protocols are written for 60 MHz, since these allow a clock to be 1% off or more. In 324 protocols, which allow 0.1%, 0.25% or 0.5%, a program on our second chip is written for 59.649 MHz |
| Roles | our first chip is a controller in protocols with an even number, and our second chip in all others |
| Wires | uio0 to uio3 of both chips, joined inside this FPGA, rest high or low as a protocol wants, and a sticky bit tells whether both chips ever drove one wire apart |
| Exchanges | four for each protocol with random words from a printed seed, a first one with as few words as its description allows, a second one with as many, then two of any length. In 15 protocols a request holds no word of a host and our controller never rests, so both chips start anew before each exchange |
| End | after all 1,000 protocols, and 8 minutes or as many as `--minutes` gives have to be enough for these |

| Count | Meaning |
|---|---|
| works | in all four exchanges a host beside our device reads each word of a request, a host beside our controller reads 0 and each word of an answer, and no other word comes |
| levels right | [`frames.py`](../board/frames.py), a port of our model in [invented](invented.md) written from [describe.md](describe.md), finds each level change of all four exchanges in its place, within limits of describe.md and one more clock for our recorder |
| stopped | our compiler names a limit in place of a program |
| wrong | anything else |

This check passes only if each verdict, its levels and a sum of both programs are as foretold in [`pair.csv`](https://github.com/HHS-EC-Demons/asic2027/blob/2e3b9459b582a6aaa4cd1062d06a740c476dc8b7/board/pair.csv), if no wire was driven apart, if an exchange right before each damaged message went well too, and if our second chip counts 170 clocks for each 171 of our first one, within 3 clocks of 17 million. A first complete run on hardware counts, and all misses get published. A protocol plays again without a count if our serial line loses bytes, and more than 20 times fail this check. At most ten protocols with wrong words or levels play once more at an end, but only first verdicts count.

`pair.csv` holds what our compiler says before any play, so 947 protocols with both programs have to work with right levels, and 53 have to stop at a limit named there.

Two faults of our compiler came out on December 29 and 30, 2026, and we repaired both before our new draw below existed, so a board tests our repaired compiler. A controller counted pauses before an answer by its own clock, so a device on another clock could answer too early or too late, which commits [94d8719](https://github.com/HHS-EC-Demons/asic2027/commit/94d8719f146889ab988eec4233eb1b48d6e9b51c) and [8cc94f3](https://github.com/HHS-EC-Demons/asic2027/commit/8cc94f3379c1a588316c04cd4d997cd8fe91d778) repair. If a controller noticed a mistake early in an answer and ended its select, our device stopped but still drove its data wire, so no later exchange worked, which commit [3e6ee70](https://github.com/HHS-EC-Demons/asic2027/commit/3e6ee7079458a98568ba5a01f5d755e83cea2e7d) repairs. These repairs change programs of 649 protocols and no verdict in `pair.csv`.

With our older compiler all 1,000 protocols played on Verilog source in [run 52615115342](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52615115342), where 947 worked, 53 stopped at a limit and none was wrong, as foretold. In 4 of 467 protocols with a damaged message no later exchange worked, which showed us our second fault. `frames.py` also called levels of 217 and 848 wrong there, because this reader took a data wire which never moves for high, and we [repaired our reader](https://github.com/HHS-EC-Demons/asic2027/commit/d9b368cf6ca6bb8ed6d0f1a425f6b0075ce76d94) too.

Practice on draws of our own then showed two more faults of our script. If a request holds no word of a host, and a select wire comes without a clock wire, our script stopped our controller before its select had ended, so right levels seemed wrong, but no protocol of our old 1,000 is of this kind. After some damaged messages our script also stopped reading before a device had given its words, so these words seemed to belong to a next exchange. We repaired [one](https://github.com/HHS-EC-Demons/asic2027/commit/48f37f1eaeadf2e92e7ba16892b0e330e0fb152d) and [another](https://github.com/HHS-EC-Demons/asic2027/commit/04a6dc8dfaf0d3077d5ae32c9b1d6bdac2b17010) before our new draw below existed. From our frozen file with all these repairs all 1,000 played once more on Verilog source in [run 52657571388](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52657571388), and each verdict, its levels and its programs came out as foretold. Our older run ended at a time limit, so fewer messages were damaged there.

| On Verilog source | Older compiler and script | Frozen file |
|---|---|---|
| protocols which work | 947 | 947 |
| with right levels | 945 | 947 |
| stopped at a limit | 53 | 53 |
| wrong | 0 | 0 |
| with a wire driven apart | 0 | 0 |
| planted mistakes which `frames.py` noticed | 1,893 of 1,894 | 1,893 of 1,894 |
| right next exchanges after a damaged message | 463 of 467 | 658 of 658 |
| damaged messages which gave a wrong word | 5 | 6 |

Of 658 damaged messages 597 were noticed, 55 did no harm and 6 gave a wrong word, in 160, 575, 649, 854, 887 and 950. This is a limit of these six protocols, although each has a check. Our device noticed a damaged request each time and stayed silent, but our controller gives a clock here, so a data wire which rests low read as an answer of 0s. A check without a first value is 0 for 0s too, so our controller took silence for a good answer. In 12 of 158 clocked protocols of this draw with an answer and a check in each frame, [a silent wire reads as an answer with a right check](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52686260162), so our new draw can show this limit too. A host could still notice in five of our six, since an answer repeats a changed word of its request there, while 160 repeats a word as sent, which was 0 here, and our controller leaves this comparison to a host. Somebody who designs such a protocol can prevent this with a check which is not 0 for 0s, such as one with `init 0xff` and no `xor`.

One planted mistake stayed unnoticed, a copy of 624 which takes each bit at a second clock edge in place of a first one. At 2.4 Mbit/s each bit still stands for 3 clocks after this second edge, where `frames.py` wants 1.49, so both copies read [equal bits](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52686260162). Only a last bit of an answer could show this mistake, since our device lets go of a wire before a second edge, but all four answers of 624 ended in a 1, which is like a wire at rest.

On a circuit read back from our bitstream 22 fast protocols of all seven codes played as foretold in [run 52657206900](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52657206900), and each of 8 planted faults came out, such as two swapped wires or one changed program word.

Both programs come from one compiler, so both chips could agree on a same mistake, and only levels would show this. So `frames.py` also reads each exchange with two copies of a description, each with one wrong detail such as an order of bits, a rate or a check, and our log counts how many of these mistakes `frames.py` notices.

Time left goes to damaged messages in protocols whose frames all have a check, except where a request holds no word of a host. Our bridge turns one data wire for as long as one bit at a random moment, and our log tells whether both chips noticed and whether a next exchange was right. A short check misses some mistakes, 1 of 16 with 4 bits, so a wrong word here is counted but fails nothing.

This check has limits. Both chips sit in one FPGA, so no pad, no cable and no noise from outside takes part, and both clocks come from one part, so their ratio never drifts. Edges which pass two real pins of an Acorn at one clock come up to one clock early or late, but our four wires never reach a pin, so `pair` neither measures nor needs delays of pins. Four exchanges for each protocol may hide a rare fault. We wrote a generator of these protocols, our compiler and `frames.py`, and both of these share a parser of descriptions, so a rule which all read in one wrong way would pass.

## A blind draw for two of our chips

Simulation has already played these 1,000 protocols, so with `--draw` this check goes on with 1,000 others which nobody has seen. We pushed these rules on December 29, 2026, before a lottery number behind this draw existed.

| Part | Rule |
|---|---|
| Lottery | [drand](https://drand.love) quicknet, [round 35269012](https://api.drand.sh/52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971/public/35269012), due December 30, 2026, 06:00:00 UTC |
| Protocols | all 1,000 which [`draw.py`](../invented/draw.py) makes from randomness of this round, in order from 0 to 999 |
| Frozen | `bench_pair.pyz` of [run 52657206900](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52657206900) holds chip, compiler, generator and script of commit [fb0daed](https://github.com/HHS-EC-Demons/asic2027/commit/fb0daeda82583a04bfafa78d785a8d5d68599564), 800,065 bytes with sha256 `675455769d65f37059a3e5647d7be0406461ffbed16112647da37b7dca53bd0d`, and nothing in this file changes before a visit |
| Simulation | neither simulation nor compiler gets this number before a real board plays, and afterwards simulation plays all 1,000 too |
| Order | our old 1,000 come first, then this draw, then damaged messages, and if a visit is too short it loses damaged messages and then highest numbers |
| Tries | a first run on hardware in which a protocol of this draw plays is our only one, and we publish its log whatever comes out |

| Count | Meaning |
|---|---|
| works | all words of all four exchanges are right on both sides, as above |
| stopped | our compiler names a limit in place of a program, and our log holds this limit |
| wrong | anything else, also an error of our own script |
| not reached | our run ended before this protocol had a verdict |

These four counts make 1,000, only first verdicts count, and levels have a count of their own as above. Our old 1,000 and this draw each have a table, and no number adds one to another. `pair` passes only if our old 1,000 end as foretold, and if this draw has no wrong protocol, no wrong levels, no wire driven apart, no wrong exchange before a damaged message and none which was not reached.

Afterwards simulation plays this draw from the same file, and we publish each protocol whose verdict, levels or programs differ between hardware and simulation, with a reason where we find one.

### Result of two chips on a real board

Two of our chips spoke 951 of these 1,000 protocols with each other on a real FPGA at a first try, 49 stopped at a limit of our compiler and none was wrong. This was our only run of this draw, on December 31, 2026, 23:40 UTC, and here is [our raw log](bench/bench_pair_20261231_234038.log).

| Code | Drawn | Works | Stopped | Wrong | Exchanges | Words | Levels right |
|---|---|---|---|---|---|---|---|
| clocked | 288 | 272 | 16 | 0 | 1,088 | 8,747 | 272 |
| async characters | 154 | 152 | 2 | 0 | 608 | 5,942 | 152 |
| pulse width or distance | 171 | 166 | 5 | 0 | 664 | 5,566 | 166 |
| Manchester | 117 | 111 | 6 | 0 | 444 | 3,727 | 111 |
| plain levels | 116 | 108 | 8 | 0 | 432 | 3,376 | 108 |
| biphase | 95 | 88 | 7 | 0 | 352 | 2,548 | 88 |
| flips | 59 | 54 | 5 | 0 | 216 | 1,795 | 54 |
| all | 1,000 | 951 | 49 | 0 | 3,804 | 31,701 | 951 |

Our old 1,000 came first, and 947 worked, 53 stopped, none was wrong and each verdict was as foretold.

Afterwards [our simulation](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53058250152) played both draws from this same file, and verdict, levels and programs of all 2,000 protocols are equal to those of our board.

| | Old draw | New draw |
|---|---|---|
| wires which both chips drove apart | 0 | 0 |
| damaged messages | 658 | 646 |
| of these noticed | 595 | 562 |
| did no harm | 56 | 83 |
| gave a wrong word | 7 | 1 |
| right next exchanges | 658 | 646 |
| planted mistakes which `frames.py` noticed | 1,894 of 1,894 | 1,900 of 1,902 |

All 8 wrong words come from a device which stayed silent, where our controller read a low wire as an answer of 0s with a right check, a limit [named above](#two-of-our-chips-in-one-fpga). Both unnoticed mistakes sit in protocol 403, which only ever sends a 7 in three bits. Its check begins with eight 1s, so three 1s never bring its polynomial into play, and a copy with another polynomial reads equal bits.

Why 49 protocols stopped is a matter of speed, since our compiler found a bit, a level or an answer too short for our 60 MHz.

## Languages our chip learns by ear

`learn` does on a real FPGA what [learn.md](learn.md) does in simulation. Two strangers speak a language which a public lottery drew, our chip only listens, a program on a Raspberry Pi writes this language down in about ten lines, and with programs made from these lines alone our chip then takes either side.

| Part | On a board |
|---|---|
| Strangers | models on this Raspberry Pi work out a same talk as in simulation, 40 exchanges or 0.2 s at least, and a player inside our FPGA puts each level on its wire at its exact clock |
| Our ear | our chip records `uio0` to `uio3` on its tape with `learn/ear.s`, and this Raspberry Pi reads each word through SPI over a serial line of 1 Mbaud |
| Talk too fast for this serial line | our player says a part again and again, `board/window.s` stops our tape about 470 changes later each time, and wherever two recordings overlap these have to agree |
| Learner | `learn/learn.py`, a process of its own which gets words of our tape and nothing else |
| Exam | our chip takes one side, our player speaks for another side as a true description has it, and a recorder inside our FPGA notes each clock on which a wire moves |
| Verdicts | as in [learn.md](learn.md#what-gets-judged) |
| Control | a language our chip speaks on both sides gives one changed copy of its lines, which has to fail |
| Wires | all four end inside this FPGA, so no pad, no cable and no other chip has a part in this |

Two things differ from simulation. Our player can not wait for anybody, so one run without an answer tells when our chip sends a request, and a next run has an answer there. A wire nobody drives reads high on this board, so if a language rests low, a first or last edge of our chip may stay unseen, and our judge then takes its place from an edge beside it.

### Practice on real boards

These languages come from a seed of ours, so results here only told us what to repair. We publish each log all the same.

| Start, UTC | Languages | Learned | One side | Gave up | Wrong | Broken | Stopped | Changed copies noticed | Raw log |
|---|---|---|---|---|---|---|---|---|---|
| December 31, 04:54 | 60 | 52 | 0 | 0 | 0 | 3 | 5 | 52 of 52 | [045425](bench/bench_acorn_20261231_045425.log) |
| December 31, 05:10 | 70 | 62 | 4 | 0 | 0 | 0 | 4 | 62 of 62 | [051041](bench/bench_acorn_20261231_051041.log) |
| December 31, 07:26 | 311 | 284 | 5 | 1 | 0 | 6 | 15 | 284 of 284 | [072639](bench/bench_acorn_20261231_072639.log) |
| December 31, 14:52 | 331 | 303 | 4 | 2 | 1 | 0 | 21 | 303 of 303 | [145218](bench/bench_acorn_20261231_145218.log) |
| December 31, 15:33 | 52 | 50 | 0 | 1 | 0 | 0 | 1 | 50 of 50 | [153347](bench/bench_acorn_20261231_153347.log) |
| January 1, 11:45, in our eighth run | 112 | 103 | 0 | 0 | 0 | 0 | 9 | 103 of 103 | [113044](bench/bench_acorn_20270101_113044.log) |

Our chip heard 5,713 exchanges with 1,050,268 level changes in our first visit, where 60 languages took 259 s, 6,226 exchanges with 1,007,587 level changes in our second one, 27,487 exchanges with 5,116,744 level changes in our third one, where 311 languages took 25 minutes, and 31,288 exchanges with 5,329,725 level changes in our fourth one, where 331 languages took 26 minutes. Verdicts here stay as each log has them, also where we found a fault of our own scripts later.

All 3 broken ones of our first visit are a fault of our script and not of our chip. On a slow talk our chip looks away for 3 clocks every 1.5 to 1.8 ms, at wires which always read high, so a long silence keeps its time. If a talk rests high too and a wire falls within 5 clocks after such a look, `ears.py` took a way back for a next look and counted one change too many, five times in a row since a same part plays each time. [`looks.py`](../board/sim/looks.py) puts looks at any moment around a change, on paper. Before our repair 28,895 of 34,614 such tapes gave each change back, and now all do.

All 4 which work on one side only in our second visit are faults of our scripts too. A line code of long and short pulses can be written in units half as long, and 3 of these 4 were learned in units half, a third and a quarter as long. Our judge worked out from both bit rates how long an answer lasts, so for such a description a next request came too early, in a rest which this language needs, and our chip rightly gave no answer. [`units.py`](../board/sim/units.py) writes drawn languages in finer units and compares what our judge asks. Before our repair 0 of 84 such descriptions got equal questions, and now all 84 do. In language 95 nearly every pause lasts longer than our tape counts and a shortest level lasts about 2,000 clocks, which was our limit for marking time. Our player expected marks, our host set none, and our chip learned too short a rest. This limit is 1,350 clocks now, and player and host use one rule.

In our third visit these four languages were learned on both sides, and 12 others found four more faults of our scripts and one limit of our learner.

| Languages | What went wrong | Now |
|---|---|---|
| 6 broken, 166, 215, 265, 277, 325 and 389 | where one wire rises and another one falls within 4 clocks, all wires read high for a moment, and `ears.py` took this for our own look away and lost a change | both changes stay, and [`looks.py`](../board/sim/looks.py) moves two wires this close too, where 26,392 of 34,260 tapes were right before and all are now |
| 217, given up | behind a last change our host wrote a last group of words twice, with old looks inside, so a line seemed to move once more | a last word alone comes twice, and our learner then learns this language from these same recorded words |
| 186, 187 and 334, one side | our chip had 17 to 30 words for its host behind an answer, its queue holds 16, and our host took none before a run was over, so our chip waited with its select wire still on | our host takes words while a run goes on, and in simulation 334 passes, which had failed there in the same way |
| 353, one side | an answer of 1.4 s filled our recorder, since our chip's own changes and their echo came one clock apart and took two words each | on slow lines both come on one clock |
| 279, one side | our learner found another bit order with other stuffing for this language, so an answer lasted one bit too long | open, this one also fails on paper |

On paper our reader now gets each word as a board writes it, and it also has to give back each level change. All 1,000 languages of practice passed through this same path before our fourth visit, 939 learned, 53 stopped, 4 one side, 3 given up, 1 wrong and none broken ([run 52984507737](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52984507737)).

Our fourth visit began with 11 languages of these 12, all but 279, and learned all of them. Of 320 new ones 292 were learned, and none broke. Two verdicts differ from paper, and both are faults of our compiler which no simulation had met.

| Language | What went wrong | Now |
|---|---|---|
| 555, one side | our chip learned a rate of 7,999 baud for a true 8,000, so a select wire leads by 30,004 clocks, and our compiler cut this pause into 30,000 and 4, which no program can keep | [a pause keeps at least 100 clocks for its rest](https://github.com/HHS-EC-Demons/asic2027/commit/7909c7ea) |
| 558, one side | a frame without any word ends with another field than a frame with words, and our program looked for its last bit where a last word has one, so an answer left 4 units early | [a last bit has one place for any field](https://github.com/HHS-EC-Demons/asic2027/commit/165fff46) |

Both were learned on a real board in our fifth visit.

### A blind draw of languages

Our languages of practice come from a seed of ours, so with `--draw` this check plays languages which nobody has seen. We pushed these rules on December 31, 2026, before a lottery number behind this draw existed.

| Part | Rule |
|---|---|
| Lottery | [drand](https://drand.love) quicknet, [round 35309812](https://api.drand.sh/52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971/public/35309812), due December 31, 2026, 16:00:00 UTC |
| Languages | those which [`draw.py`](../invented/draw.py) makes from randomness of this round, in order from 0 |
| Frozen | `bench_acorn.pyz` of 839,789 bytes, with sha256 `dd7ffed5a8618444d873d9ab7f667fd903a4547a20e4b13e8768b70a9a9d5723`. Each file inside equals one of [run 52990736953](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52990736953) and of commit [082cb114](https://github.com/HHS-EC-Demons/asic2027/commit/082cb11454a92e26ee9f34fee2b9da845ef2e3e2), so chip, compiler, learner, judge and script are fixed until our last visit |
| Simulation | neither simulation, compiler nor learner gets this number before a real board has played |
| How many | all 1,000 in up to four visits of 28 minutes each, on whichever board is free, where a next visit goes on with a next number. If these end earlier, we count what they reached |
| Tries | a first verdict of a language is its only one, and we publish each log whatever comes out. Each language a visit has begun gets its verdict, and if a visit breaks off, one without a verdict comes first in a next visit |

| Count | Meaning |
|---|---|
| learned | with learned lines our chip passes an exam on either side |
| one side | our chip passes as controller only, or as device only |
| gave up | our learner writes no lines |
| wrong | our learner writes lines, and our chip fails on both sides |
| stopped | our compiler has no program for this language even with true lines, and our log holds its reason |
| broken | anything else, also an error of our own script |

`learn` passes if at least 90 of 100 played languages count as learned, if none is broken, and if each changed copy of learned lines fails. Afterwards simulation plays each of these languages from this same file, and we publish each one whose verdict differs, with a reason where we find one.

#### Result of this draw

On three real boards our chip heard these 1,000 languages, our learner on a host learned 946 from what our chip heard, and our chip then spoke each of these on both sides. Our rule still counts this check as failed, since our learner ended with an error on one language and none may break.

| Start, UTC | Languages | Learned | One side | Gave up | Wrong | Broken | Stopped | Changed copies noticed | Raw log |
|---|---|---|---|---|---|---|---|---|---|
| December 31, 2026, 16:02 | 421 | 394 | 3 | 2 | 0 | 0 | 22 | 394 of 394 | [160211](bench/bench_acorn_20261231_160211.log) |
| December 31, 2026, 16:33 | 395 | 374 | 4 | 0 | 2 | 0 | 15 | 374 of 374 | [163354](bench/bench_acorn_20261231_163354.log) |
| December 31, 2026, 17:05 | 184 | 178 | 0 | 0 | 0 | 1 | 5 | 178 of 178 | [170549](bench/bench_acorn_20261231_170549.log) |
| all | 1,000 | 946 | 7 | 2 | 2 | 1 | 42 | 946 of 946 | |

Our chip heard 92,430 exchanges with 16,050,191 level changes for this. For 42 languages our compiler has no program even with true lines, and our logs hold a reason for each, for example a next bit which is due sooner than a program can write it. Our learner missed 12 more. On paper, where our learner gets each talk without any chip, all 1,000 verdicts are the same as on our boards ([run 53007386127](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53007386127)).

| Languages | What went wrong |
|---|---|
| 893, broken | our learner tried a wrong guess where messages have two lengths and no field tells which, and ended with an error in place of a next guess. This is [repaired](https://github.com/HHS-EC-Demons/asic2027/commit/0cdf2df9), and it now learns this language from this same recording, but our count above stays |
| 87 and 275, gave up | no rule found for bits of an answer |
| 232, 575, 649 and 678, one side | a clock runs on between request and answer while a wire rests, and our learner put this border 2 to 4 bits off |
| 129 and 401, one side, and 780, wrong | each message is always the same, so little tells one reading from another. An answer lost its first two bits, a UART was read as another line code, and two wires were swapped |
| 676, one side, and 548, wrong | one line code was read as another one close to it |

#### Simulation against our boards

Our simulation played all 1,000 languages with equal scripts on a whole board made from our source, and 999 got the verdict of our boards. Of these [run 53007386127](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53007386127) played 989 before GitHub's time limit ended four of its parts, and [run 53090689507](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53090689507) played the other 11.

Language 269 was learned on a board and broken in simulation, by a fault of our script. Two parts of a long talk share 40 changes, and our script joins both where these are equal. Just before one of these changes our chip looked away in one part and not in another, so both told slightly different times and nothing was equal. Our script now [allows this difference beside a look](https://github.com/HHS-EC-Demons/asic2027/commit/2fc81418), and with this repair simulation learns [language 269 too](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53089945871).

Both strangers and our chip sit in one FPGA here, so no pad, cable or other chip had a part, and languages come from [`draw.py`](../invented/draw.py), which we wrote.

## Our chip on an Arty

An Acorn has no wires for SPI, JTAG and four Ethernet signals, but an Arty at ps1 has 24 wires to a Raspberry Pi 4 and an Ethernet part. So this run lets a Raspberry Pi's own SPI controller, OpenOCD over JTAG and a real Ethernet part talk with our chip. We pushed these rules before any run on an Arty.

| Part | Fixed before |
|---|---|
| Board | an Arty A7-35T beside a Raspberry Pi 4 at [ps1](https://ps1.fpgas.online/fpgas/) which nobody uses |
| File | `bench_arty.pyz`, sha256 `593e80038616e58e76f24f16c3dfcdafe929eb41486ab5243eec2c97ee6cf295`, packed from commit [`bc1604c8`](https://github.com/HHS-EC-Demons/asic2027/commit/bc1604c8), 860,274 bytes |
| Bitstream | placement of [run 52480414499](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52480414499), all 14 threads at 30 MHz, whose source equals ours today |
| Checks | all in `--list` with limits written there, and a check is skipped only if its part, its wires or its Linux driver is not there. `lottery`, `lottery-inside`, `learn` and `pair` need an Acorn and are skipped |
| Tries | one run, which counts whatever comes out, and we publish its raw log |
| Before | all checks but 6 with Linux drivers and `ps2` passed on a circuit read back from this bitstream in [run 53059078809](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53059078809) |

For this image our scripts also look for overlays of Linux in a folder beside its kernel, where it keeps its only copy, and for other visitors on an Arty's serial port.

### This run stopped before a load

On January 1, 2027 at 02:54 UTC our file began on board `pi3`, and its first look found nobody else. Four seconds later, just before loading our bitstream, a second look found a program in another visitor's login, so our file stopped as its rules want ([log](bench/bench_arty_20270101_025406.log)). None of our checks ran and this board never held our chip. So our chip has not run on an Arty yet, and this run is not evidence for or against any check.

## Runs on hardware

Run 1 used one Acorn CLE-215+ beside a Raspberry Pi 5 at fpgas.online, runs 2 and 3 used another one, runs 4 and 6 a third one, runs 5 and 7 a fourth one and run 8 a fifth one. All had a same bitstream of [run 52345069648](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52345069648) and rules fixed before.

| Run | Start, UTC | Passed | Failed | Hung | Never started | No part there | Raw log |
|---|---|---|---|---|---|---|---|
| 1 | December 29, 05:35 | 14 | 4 | 1 | 4 | 7 | [053534](bench/bench_acorn_20261229_053534.log) |
| 2 | December 29, 10:06 | 18 | 5 | 0 | 0 | 8 | [100639](bench/bench_acorn_20261229_100639.log) |
| 3 | December 29, 14:01 | 22 | 1 | 0 | 0 | 8 | [140135](bench/bench_acorn_20261229_140135.log) |
| 4 | December 29, 23:13 | 22 | 2 | 0 | 0 | 8 | [231321](bench/bench_acorn_20261229_231321.log) |
| 5 | December 30, 05:42 | 25 | 0 | 0 | 0 | 8 | [054236](bench/bench_acorn_20261230_054236.log) |
| 6 | December 30, 12:47 | 27 | 2 | 0 | 0 | 8 | [124748](bench/bench_acorn_20261230_124748.log) |
| 7 | December 30, 14:17 | 29 | 0 | 0 | 0 | 8 | [141741](bench/bench_acorn_20261230_141741.log) |
| 8 | January 1, 11:30 | 30 | 0 | 0 | 0 | 8 | [113044](bench/bench_acorn_20270101_113044.log) |

No cause lies in `src`, which is unchanged since before our first run. Causes lie in our programs, in our script and in how a real wire differs from a simulated one.

| Run | Check | What went wrong | Cause | Repair |
|---|---|---|---|---|
| 1 | `names`, `digits` | no name, or a right name after a late first byte | `identify` and `number` went through all rates while a wire was still silent, so a sender which began later missed a round of its own rate | both programs start at a first edge |
| 1 | `nine` | right name at 2,400 baud, but wrong bytes from before this name | a recording counts at most 131,071 clocks between two edges, only 5.2 bits at this rate | this check now counts 42 bytes which start after a name |
| 1 | `played` | no name for 1 of 4 SPI senders | a rise crossed a pad one clock faster than a fall, so some data changed before its clock edge | clock and select pass real pads, and data stays inside this FPGA |
| 1 | `played` | no name for 1 of 4 Ethernet senders | one play of 1 ms gives no name alone, and a next one came only 0.5 s later | plays follow each other after 3 ms |
| 1 | `capture` | no end | Linux removes an I2C bus only once its files are closed, and our script held one open | our script closes this file first, and each command and each check has a time limit |
| 2 | `i2c`, `eeprom`, `linux-eeprom`, `linux-1wire` | 1 of 100 transfers without an answer, bytes shifted by one bit, or a command lost | only a resistor pulls these wires up, so a level moves slowly, and our pads saw pulses of 1 to 3 clocks beside edges | one more thread per wire copies a level only 67 ns after an edge, or 200 ns on 1-Wire, so shorter pulses stay out |
| 2 | `capture` | serial bytes right, SPI bytes wrong | this Raspberry Pi noted some edges about 40 us late, and our clock changed every 50 us, so two edges ran together | our clock changes every 500 us |
| 3 | `nine` | 1 of 12 fast serial messages, at 230,400 baud, named on its right wire and at its right rate, but as an inverted one, with wrong bytes | read upside down, its levels by chance begin with 11 valid bytes in a row too, and our naming program wants 8, a mistake we knew from [recordings of strangers](signals.md) | `nine` [names a UART only once a polarity is proven](signals.md#round-four) since commit a9a14c1, and our eighth run played a later version, of commit 58235dbc, and named 19 of 19 |
| 4 | `nine` | no name within 700 bytes at 1,200 baud, then a right one after 13 more, with 29 of 29 later bytes right | rounds last twice as long in each pass, and this slowest rate joins only once rounds are long, so our check gave up too soon | this check now waits for up to 2,800 bytes, and passed in our fifth run |
| 4 | `lottery` | 382 of 8,640 answers not equal to our simulation | our script measured delays of real pins while all four wires moved at once, where edges come sooner or later than a lone one | [delays of a lone edge](#why-our-fourth-run-failed-this-check) make all but 24 equal, and our fifth run measured these |
| 6 | `linux-lights` | all 150 bytes of 10 pictures came right, but our script found none equal | two dark pictures of this driver filled our chip's queue, and three words stayed behind for our script, which had emptied this queue only once | our script reads until nothing comes for 0.3 s, and this check passed in our seventh run |
| 6 | `linux-knob` | no count | our script took 24 bytes for each event of Linux, but a program of 32 bits gets 16 | our script takes this size from its own Python, and this check passed in our seventh run |

All repairs of our first two runs held in our next six. In each of these `names` named 16 of 16 senders, `played` 36 of 36 and `digits` 14 of 14, while `nine` named 18 of 19 in our third and fourth run and 19 of 19 in our last four. Recordings of all four checks with slow wires in our second run hold 30 levels of at most 50 ns among 12,056 changes, at 21 places, of which 16 lie at most 8 clocks before a rise and 5 on a wire which rests low. I2C's fast mode wants a part to ignore [pulses of up to 50 ns](https://www.ti.com/document-viewer/ja-jp/LMK3H0102/datasheet/GUID-XXXXXXXX-SF0T-XXXX-XXXX-000000286393), and Analog Devices [describes](https://www.analog.com/en/resources/design-notes/1wirereg-extended-network-standard.html) how noise on a rise puts a 1-Wire part out of step, so newer parts ignore a short time after each rise. Our programs counted each pulse as an edge. With such pulses in a simulation our old programs miss too, but recordings of `i2c` and `eeprom` had ended before their misses. Our third run proved this cause on that same board, where only our programs and our script had changed. Its recordings of these four checks hold 96 such pulses among 32,211 changes, and all four passed.

![A pulse of 17 ns on a real I2C wire, 83 ns before this wire rose for good, from our raw log, and a net behind `clean`, computed, which rises once](bench/pulse_20261229_100639.svg)

Three rules changed after our first run. `nine` counts 42 bytes sent after a name at its three slowest rates, where a recording counted before, `played` stops after 8 plays and for Ethernet after 30, and `pads` is new. After our second run `eeprom` reads its image back in two halves, `capture` uses this slower clock, and all four checks with slow wires count short pulses. Our tape records raw wires, so no filter of ours can sit before `identify`, and a short pulse may cost a word in `names`, but did not in our third run. Its simulated wires have no such pulses.

Program `nine` did not change, so an SPI sender whose data moves one clock before its clock edge still gets no name, and bytes from before a name can still be wrong at these three rates.

Our simulation had missed these faults, since senders began at once, pads had no delay, only an Arty played all 36 senders, and slow wires made no pulses. Each repaired fault now has a test which fails without its repair.

| Fault | Fails without its repair | Passes with it |
|---|---|---|
| a sender which begins late | [run 52464895687](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52464895687) | [run 52464946147](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52464946147) |
| data before its clock edge | [run 52466395134](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52466395134) | [run 52482304053](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52482304053) |
| bytes from before a name at 2,400 baud | [run 52482304053](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52482304053) | same run, by [`visit.py`](../board/sim/visit.py) |
| short pulses on slow wires | [run 52503338252](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52503338252) | [run 52505979434](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52505979434) |

A next run has to answer these points.

| Point | Checks |
|---|---|
| an Arty or a Basys 3 works as well, with an Ethernet part, a USB cable, a keyboard, SPI of a Raspberry Pi and OpenOCD | `phy`, `usb`, `ps2`, `spi`, `flash-copy`, `jtag`, `listen`, `swd` |
