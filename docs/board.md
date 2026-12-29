# FPGA bench

`board/` builds our unchanged chip with all 14 slots for three FPGA boards. One file per board holds a bitstream, our programs and a script, which loads this chip, runs up to 32 physical checks, saves a raw log, draws recorded levels with decoded bytes and prints one table. Four lamps on each board show every name and digit in binary, with 1 to 9 for `uart`, `spi`, `i2c`, `usb`, `ethernet`, `jtag`, `swd`, `ps2` and `can`, or 0 for no name, and with 10 for a drawing which is no digit and 15 for no answer.

Our chip first ran on hardware on December 29, 2026, at 60 MHz on a public Acorn, where 14 of 30 checks passed, 4 failed, 1 hung, 4 never started and 7 had no part there, as our [raw log](bench/bench_acorn_20261229_053534.log) shows. [Causes and repairs](#first-run-on-hardware) of all misses are known, but only a second run can prove these repairs on hardware. Other results on this page come from simulation, and line 1 of each raw log says HARDWARE or SIMULATION. Before a simulation starts, [`readback.py`](../board/sim/readback.py) turns each finished bitstream back into a circuit, bit by bit with [prjxray's database](https://github.com/openXC7/prjxray-db), so our checks run on exactly those bits a board gets.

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

![Levels of four programs of our chip on a real Acorn on December 29, 2026, with bytes decoded from these levels](bench/bench_acorn_20261229_053534.svg)

| Board | FPGA | Our clock | Highest clock in its timing report | LUTs used | Set bits read back, all with a known meaning | Free wires |
|---|---|---|---|---|---|---|
| Acorn CLE-215+ | xc7a200t | 60 MHz | 68.8 MHz | 17,898 of 134,600 | 912,779 | 2 and a serial line, all to a Raspberry Pi 5 |
| Arty A7-35T | xc7a35t | 30 MHz | 42.8 MHz | 18,650 of 20,800 | 990,603 | 32, of which 24 go to a Raspberry Pi |
| Basys 3 | xc7a35t | 30 MHz | 42.3 MHz | 18,455 of 20,800 | 964,755 | 32 |

Our chip is made for 60 MHz, but an Arty and a Basys 3 run at half of this clock, so programs with fixed times get halved constants there, and `played` sends each protocol at half speed.

All 136 pins in our pin lists match lists by [Digilent](https://github.com/Digilent/digilent-xdc) and [LiteX](https://github.com/litex-hub/litex-boards/blob/master/litex_boards/platforms/sqrl_acorn.py).

[`placer.sh`](../board/placer.sh) builds our placer, nextpnr, with an [unmerged change](https://github.com/openXC7/nextpnr/pull/336) on top, which adds hold time to paths between two clock regions with a target of 0.7 ns, because [a report](https://github.com/openXC7/nextpnr/issues/346) describes bitstreams of an October version which met timing and still failed on a board. openXC7's measurements show 0.5 ns to a flip-flop and 0.67 ns to a memory as enough, so [`pick.py`](../board/pick.py) keeps one of four placements per board, first by fewest paths under these needs, then by 0.7 ns on every path, and then by clock. By nextpnr's count, least hold time left is 0.30 ns inside a region and 0.71 ns between regions over all three boards.

## Run on a public board

[fpgas.online](https://docs.fpgas.online/en/latest/) lends boards for free, with no account and no booking. [Adelaide](https://welland.fpgas.online/fpgas/) lists five Acorn cards. [Chicago](https://ps1.fpgas.online/fpgas/) lists Arty boards, but no camera of a live Arty was found there on December 28, 2026.

| Step | What to do | Minutes |
|---|---|---|
| 1 | Get `bench_acorn` for Adelaide from [run 52482304053](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52482304053) or `bench_arty` for Chicago from [run 52480414499](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52480414499), which needs a GitHub login, and unzip this artifact | 1 |
| 2 | Open a board nobody else uses, press upload and choose `bench_acorn.pyz` or `bench_arty.pyz` | 1 |
| 3 | Type one line from below in its terminal, and read a table at its end | 5 on an Acorn, 3 on an Arty |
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

`--list` prints a fixed rule for each check, and a failed check stays in its raw log. Simulated results come from circuits read back from our bitstreams, first from an Acorn at 60 MHz in [run 52482304053](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52482304053), whose bitstream equals our one on hardware, and else from an Arty or a Basys 3 at 30 MHz in [run 52480414499](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52480414499), where flash, Ethernet part, Raspberry Pi and laptop are models.

| Check | What a pass means | Result on a read back circuit | Result on an Acorn on December 29, 2026 |
|---|---|---|---|
| `who` | our bitstream runs, with 14 slots and a commit of its own source | 14 slots | 14 slots |
| `clock` | our clock generator makes its rate within 1% | 1.0000 s | 1.0001 s |
| `memory` | all 1,535 words of our memories keep random bits | 0 words wrong | 0 words wrong |
| `wires` | each wire ends where its bench says | 24 pins and 21 GPIO follow, JC1 and JC2 crossed | 2 pins and 2 GPIO follow |
| `loop` | `uart_tx` and `uart_rx` talk over a real wire | 0 bytes wrong, over a wire from JA1 to JB1 | 0 bytes wrong, over one pin |
| `edges` | edges of `uart_tx` and `spi_ctrl` leave on their exact clocks, by a recorder inside this FPGA | 92 serial and 256 SPI edges, none off | 104 serial and 256 SPI edges, none off |
| `pads` | a pin of this FPGA delays rises and falls by at most 1 clock against each other | rises 1 clock apart, falls 0 clocks apart | newer than this run |
| `reply` | `flash_guess` answers a status command in 6 clocks at 60 MHz, where `flash_plain` takes 24 | 6 clocks or 100 ns, flash_plain 24 clocks or 400 ns | 6 clocks or 100 ns, flash_plain 24 clocks or 400 ns |
| `serial` | a serial chip with a clock of its own swaps bytes with our chip at 6 rates up to 921,600 baud | 0 bytes wrong | 0 bytes wrong |
| `formats` | 7 and 8 data bits, both parities and 2 stop bits work with this serial chip | 5 formats, 0 bytes wrong | 5 formats, 0 bytes wrong |
| `rate` | `uart_guess` finds an unknown baud rate of a real sender | 8 of 8 rates right | 8 of 8 rates right |
| `flash` | `spi_ctrl` reads id and data of a real flash | spansion, id 010219, 64 bytes read | spansion, id 010219, 64 bytes read |
| `silent` | `probe` finds a real flash which never speaks first, on wires in random order, and names each wire | spansion flash found 1 of 1 times, id 010219 | spansion flash 010219 found 4 of 4 times |
| `phy` | `mdio_ctrl` reads both ids of a real Ethernet part | address 1, id 2000 5c90 | no such part |
| `usb` | a laptop takes `usb_kbd` for a keyboard, and turns its light on and off | found, light went on and off | no such part |
| `ps2` | `ps2_host` talks with a real keyboard | echo right, 4 light commands taken | no such part |
| `i2c` | `i2c_regs` answers an I2C controller of a Raspberry Pi | 0 of 10 wrong at 100 kHz | 0 of 100 wrong at 100 kHz |
| `eeprom` | `i2c_eeprom` keeps an image which a Raspberry Pi writes in pages | 24 bytes equal, busy 5 times | 256 bytes equal, busy 191 times |
| `spi` | `spi_regs` answers an SPI controller of a Raspberry Pi | 0 of 8 frames wrong | no such wires |
| `flash-copy` | `flash_guess` works as a flash of a Raspberry Pi | id 010215, 32 bytes equal by two read commands | no such wires |
| `jtag` | OpenOCD, a stock debugger, finds `jtag_tap` | id 0x4ba09477 | no such wires |
| `names` | `identify` names unknown senders with wires and rate | uart 8 of 8, spi 4 of 4, i2c 4 of 4 | failed, no name for its first sender |
| `nine` | `nine` names real talk of a serial chip, a flash and a Raspberry Pi on wires in random order, and tells each word | serial 3 of 3, slow serial 1 of 1, flash 2 of 2, Raspberry Pi 1 of 1 | failed, serial 12 of 12, slow serial 2 of 3, flash 4 of 4 |
| `played` | `nine` names all nine contest protocols, whose levels this FPGA plays on its own pins | 36 of 36 senders of 9 protocols | failed, 34 of 36 senders |
| `listen` | `identify` names and reads talk between a Raspberry Pi and a real flash | flash id 012018, 16 bytes heard right | no such wires |
| `digits` | `number` names drawn digits which arrive by serial line | 14 of 14 right | failed, 6 of 14 right |
| `capture` | a Raspberry Pi decodes bytes of our chip from edges on a wire | 32 bytes decoded, a serial bit takes 104.167 us | hung |
| `swd` | OpenOCD finds `swd_target` | not simulated | never started |
| `linux-eeprom` | Linux driver `at24` takes `i2c_eeprom` for a 24c02 and writes 32 bytes | not simulated | never started |
| `linux-1wire` | Linux driver `w1_therm` reads 21.5 degrees from `ds18b20` | not simulated | never started |
| `linux-dht` | Linux driver `dht11` reads 21.5 degrees from `dht22_sensor` | not simulated | never started |
| `lottery` | `nine` gives same answers as in simulation for [thousands of hidden devices](#hidden-devices-on-a-real-fpga) | 27 of 27 answers equal | newer than this run |

A check without its part is skipped. So `phy` needs an Arty, `ps2` a Basys 3, `usb` one of both, `i2c`, `eeprom`, `capture`, `linux-eeprom`, `linux-1wire` and `linux-dht` a Raspberry Pi on our wires, and `spi`, `flash-copy`, `jtag`, `listen` and `swd` an Arty in Chicago.

## Hidden devices on a real FPGA

`lottery` plays devices of our [larger blind test](signals.md#larger-blind-test) into our chip on a real FPGA, and compares each answer with a simulation of equal levels and equal delays. We fixed these rules before any run of this check on hardware.

| Part | Fixed before |
|---|---|
| Devices | 8,640 rows of [blind_lottery.csv](signals/blind_lottery.csv), drawn by a public lottery after `programs/nine.s` was final |
| Order | turns of 36 devices, four of each protocol, shuffled by seed of a run |
| End | after 8 minutes, or as many as `--minutes` says, and always at an end of a turn |
| Levels | a computer beside this board makes levels of each device from its seed, and a device whose levels have another hash than in our simulation is not played and fails this check |
| Pins | two wires of each device pass both real pins of an Acorn and two stay inside its FPGA, as in `played`. Clock and select go first, then data, then free wires, but `ethernet` data stays inside, since half a bit lasts 3 clocks there and a fall comes 1 clock late |
| Delays | a fall took one clock longer than a rise through a real pin of our first Acorn, but only through one of two pins of our second one. So this check first plays 100 falls and 100 rises on all four wires, and our chip's own tape tells how many clocks later each pin gives a rise and a fall. Our simulation played all devices with nine such pairs of delays, and answers count against those of this board |
| Length | levels end 0.1 ms after a name came in simulation, or after 4,096 changes without a name, since our player holds no more |
| Start | our chip gets a reset before each device, and `nine.s` starts 5 µs before its first level |

| Count | Meaning |
|---|---|
| right | protocol, each wire and polarity are as sent, and a rate is within 3% |
| wrong | any other name |
| no name | none came until 1.3 ms after last levels, also where our player was full too soon for a name |
| equal | name, wires, rate, count of words and a hash of all words are as in simulation with delays of this board |
| different | any other answer, and our log then keeps all of its words |

This check passes only if all answers are equal. A device plays again without a count if our serial line loses bytes of an answer, and our log counts how often. First ten devices with a different answer play once more at an end, so our log also has all levels on our bridge and a last 512 changes on our chip's own tape, but only first answers count. `expect.py again` then plays exactly these levels in simulation, which shows whether late edges alone explain a difference.

## First run on hardware

This run used an Acorn CLE-215+ and a Raspberry Pi 5 at fpgas.online, a bitstream of [run 52345069648](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52345069648), and rules fixed before. A load took 93 s and all checks up to `capture` took 81 s. In `reply` a rise crossed pads of this Acorn one clock, 17 ns, faster than a fall, while both took equal time on wires inside this FPGA.

| Check | What went wrong | Cause | Repair |
|---|---|---|---|
| `names`, `digits` | no name, or a right name after a late first byte | `identify` and `number` went through all rates while a wire was still silent, so a sender which began later missed a round of its own rate | both programs start at a first edge |
| `nine` | right name at 2,400 baud, but wrong bytes from before this name | a recording counts at most 131,071 clocks between two edges, only 5.2 bits at this rate | this check now counts 42 bytes which start after a name |
| `played` | no name for 1 of 4 SPI senders | a rise crossed a pad one clock faster than a fall, so some data changed before its clock edge | clock and select pass real pads, and data stays inside this FPGA |
| `played` | no name for 1 of 4 Ethernet senders | one play of 1 ms gives no name alone, and a next one came only 0.5 s later | plays follow each other after 3 ms |
| `capture` | no end | Linux removes an I2C bus only once its files are closed, and our script held one open | our script closes this file first, and each command and each check has a time limit |

Three rules changed after this run. `nine` now counts 42 bytes sent after a name at its three slowest rates, where a recording counted before, `played` stops after 8 plays and for Ethernet after 30, and `pads` is new.

Program `nine` did not change, so an SPI sender whose data moves one clock before its clock edge still gets no name, and bytes from before a name can still be wrong at these three rates.

Our simulation had missed these faults, since senders began at once, pads had no delay and only an Arty played all 36 senders. With pads as on hardware, our old order of wires loses this same SPI sender in [run 52466395134](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52466395134), and a new order finds all 36 in [run 52482304053](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52482304053). There [`visit.py`](../board/sim/visit.py) also sends bytes of this first run at 2,400 baud again, and a recording gives same first 27 words as on hardware, while 42 of 42 bytes sent after a name are right. Two new tests fail with old programs in [run 52464895687](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52464895687) and pass with new ones in [run 52464946147](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52464946147).

A second run has to answer these points.

| Point | Checks |
|---|---|
| a real bench with nobody else gives `look free` | `--look` |
| both repaired programs name real senders after any silence | `names`, `digits` |
| all 36 senders get a name through real pads | `pads`, `played` |
| thousands of hidden devices get equal answers on hardware and in simulation | `lottery` |
| bytes sent after a name are right at 1,200, 2,400 and 4,800 baud | `nine` |
| a Raspberry Pi decodes bytes of our chip without help of our recorder | `capture` |
| Linux drivers take our chip for real parts | `linux-eeprom`, `linux-1wire`, `linux-dht` |
| an Arty or a Basys 3 works as well, with an Ethernet part, a USB cable, a keyboard, SPI of a Raspberry Pi and OpenOCD | `phy`, `usb`, `ps2`, `spi`, `flash-copy`, `jtag`, `listen`, `swd` |
