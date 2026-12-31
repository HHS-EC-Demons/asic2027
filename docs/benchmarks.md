# Benchmarks

Numbers of our chip come from simulation of our Verilog or from our layout. A [real FPGA board](board.md) ran our chip but gave none of these numbers, while many numbers of other teams come from boards. A higher number is better for rates, counts, shares and clock, and a lower number is better for times, steps, edges moved, cells and power.

<!-- best -->
Ours is ahead in 15 benchmarks, another design is ahead in 7, 6 are level and 5 are counted apart. Rates and times of ours come from [run 52262929703](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52262929703).

| benchmark | ours | best of others | ahead |
| --- | --- | --- | --- |
| uart send | 30 Mbaud, 15 bytes with no gap in one format, [uart_fast.s](../bench/uart_fast.s) | 7.5 Mbaud, fastest setting whose test passes, [Chameleon][1] in simulation | ours |
| uart receive | 12 Mbaud, 14 bytes with no gap from senders 3% off in one format from tape, [uart_fast_rx.s](../bench/uart_fast_rx.s) | 3.75 Mbaud, fastest setting whose test passes, [Chameleon][1] in simulation | ours |
| uart on one clock | 30 Mbaud, one chip talks to itself with no gap between 15 bytes, [uart_fast_rx.s](../bench/uart_fast_rx.s), [uart_fast.s](../bench/uart_fast.s) | 30 Mbaud, one chip talks to itself on one clock, [Chameleon][1] in simulation | same |
| spi controller | 30 MHz, bytes both ways in four modes by two threads, [spi_fast.s](../bench/spi_fast.s) | 25 MHz, its highest rate, [Four harts][2] in simulation | ours |
| spi target | [18 MHz](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52719691289), answers fast read of a flash, [flash_guess.s](../programs/flash_guess.s) | 5.9 MHz, its highest rate, [Four harts][2] in simulation | ours |
| dual spi | 60 Mbit/s, reads a flash on two wires, [quad_ctrl.s](../programs/quad_ctrl.s) | none published |  |
| quad spi | 120 Mbit/s, reads and writes a flash on four wires, at most 48 words a burst, [quad_fast.s](../bench/quad_fast.s) | 60 Mbit/s, four wires at 15 MHz with a flash chip, [PRISM][3] on an FPGA | ours |
| i2c controller | 2.14 MHz, a memory answers and no byte is wrong, [i2c_multi.s](../programs/i2c_multi.s) | 1.67 MHz, fastest setting whose test passes, [Chameleon][1] in simulation | ours |
| i2c by its standard | 1 MHz, keeps every time of a standard for 1 MHz, [i2c_multi.s](../programs/i2c_multi.s) | 0.625 MHz, fastest which keeps every time of its standard, [Chameleon][4] in simulation | ours |
| i2c target | 1.2 MHz, answers as a memory of 256 bytes, [i2c_eeprom.s](../programs/i2c_eeprom.s) | 0.833 MHz, safe at every phase of its clock, [Chameleon][1] in simulation | ours |
| can | 1.25 Mbit/s, hears frames of senders 0.5% off, [can.s](../programs/can.s) | 1 Mbit/s, 2000 of 2000 frames right with a controller of an ESP32, [Escapement][5] on an FPGA | ours |
| usb | 12 Mbit/s, a keyboard at full speed answers its host, [usb_fs_kbd.s](../programs/usb_fs_kbd.s) | 12 Mbit/s, host and device on two engines, [Vernier 64][6] on an FPGA | same |
| ethernet | 10 Mbit/s, sends frames of 14 to 256 bytes, [eth.s](../programs/eth.s) | 10 Mbit/s, sent 200 of 200 frames and received 69 of 69, [Escapement][7] on an FPGA | same |
| jtag host | 20 MHz, scans of two devices, tdo read on a next fall, [jtag_fast.s](../bench/jtag_fast.s) | 10 MHz, read a Zynq chip, [PRISM][3] on an FPGA | ours |
| jtag target | 2.5 MHz, scans of a chain and a walk through all states, [jtag_tap_fast.s](../bench/jtag_tap_fast.s) | 1.7 MHz, a debug probe started 100 of 100 times, [Four harts][2] on an FPGA | ours |
| swd host | 15 MHz, reads and writes of a port, each burst starts at once, [swd_fast.s](../bench/swd_fast.s) | 8.3 MHz, its highest rate, [Cleo][8] in simulation | ours |
| swd target | 4 MHz, reads and writes by a probe, [swd_target.s](../programs/swd_target.s) | 1.2 MHz, its highest rate, [Four harts][2] in simulation | ours |
| host link | 10 Mbit/s, random words written then read back | 199.9 Mbit/s, bursts of 4096 words on four wires, [Wirelingo][9] in simulation | theirs |
| answer | 33.4 to 50.0 ns, armed before an edge comes | 70 to 90 ns, 3 to 4 clocks from an input edge to an output edge, [Cleo][8] in simulation | ours |
| first answer | [33.7 to 49.9 ns](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52719691289), from last bit of read status to a flash reply by one thread which branches on each bit, [flash_early.s](../bench/flash_early.s), beside four guesses with 50.3 to 66.6 ns and one thread which waits for a whole command with 366.9 to 383.1 ns | none published |  |
| aimed answer | 0.0 to 16.6 ns, a change aimed ahead at an edge of a 1 MHz clock, how far off | 20 ns, a reply aimed ahead of a clock edge, [Four harts][2] on an FPGA | ours |
| output step | 16.7 ns, least change of a pulse | 0.23 ns, typical corner of its layout, [Vernier 256][10] in a layout | theirs |
| input step | 16.6 ns, spread of measured times of an edge | 0.4 ns, step of an edge time, [Vernier 64][11] in a layout | theirs |
| reload | 0 edges, 20 reloads beside two waves and a uart, edges moved | 0 clocks, no edge of a sound moved during five reloads, [Lyrebird][12] in a layout | same |
| reload time | 203 us, 46 instructions come from a host at 7.5 Mbit/s and start | none published |  |
| programs at once | [14](../src/top.v), threads on one shared pipeline | 14, threads on one shared pipeline, [Moirai][13] | same |
| programs | [170](../programs), programs | 345, programs, [Loom][14] | theirs |
| first run | [13 of 33](../docs/unseen.csv), first programs of unfamiliar protocols which needed no repair, while 16 did and 4 only failed in a wrong test | 24 of 24, invented exchanges, [protocol-emulator][15] on an FPGA | counted apart |
| last run | [33 of 33](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52546938012), unfamiliar protocols after repairs on finished gates | 48 of 48, 16 known and 32 invented, [Lyrebird][12] in simulation | counted apart |
| decoders | [123 of 123](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52618907139), protocol decoders of sigrok's library, each reads pins of our chip and says what our tests expect | 82 of 82, protocols of sigrok's library in an order drawn by a public number after its chip was final, each also while a debugger halts it, [Fermata][16] in simulation | counted apart |
| naming | [10282 of 10560](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52860180058), made traffic of nine protocols drawn by a public lottery after our program was final, named by our chip alone, while 278 got no name and none got a wrong one | 400 of 400, random line codes named by a PC, [Tessera][17] in simulation | counted apart |
| hidden recordings | [169 of 308](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52463446788), recordings by 81 strangers with protocol, wires and rate hidden, played once after this program was final, while 131 got no name and 8 got a wrong one, and on 320 others it was tuned on 212 are right and 0 wrong | none published |  |
| recordings | [401 of 403](../docs/signals/known.csv), recordings both teams played, where a program for a known protocol hears all words sigrok hears, and Chameleon hears all in 372 of these | 373 of 407, a program for a known protocol hears all words sigrok hears, [Chameleon][18] in simulation | counted apart |
| faults | [1746 of 1901](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52772851355), changes of one symbol, one at each operator, constant, condition and assignment of our source, of which 155 change nothing anybody can read, see [faults.csv](faults.csv) | 3229 of 3474, 245 change nothing, [Lyrebird][12] in simulation | same |
| clock | [63.1 MHz](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52412428710), slow corner and 94.4 typical | 65.3 MHz, slow corner and 106.1 typical, [Moirai][13] in a layout | theirs |
| cells | [40096](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52412428710), standard cells | 32312, standard cells, [Vernier 64][11] in a layout | theirs |
| power | [8.89 mW](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52340811609), sends a uart at 50 MHz as Escapement does, since 37.8 mW in our layout report assume activity on every net and compare with no other design | 3.13 mW, sends a UART at 50 MHz, [Escapement][19] in a layout | theirs |

[1]: https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/bc2dc30d28a42abdb6db09812ceaf9b30d381cc3/docs/rates.md
[2]: https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/597a62fea024bb32492882014d2c39c264e68189/README.md
[3]: https://github.com/kdp1965/ihp-um-janestreet-prism/blob/68813dc522ed5ebc8d444b954d896bddd7d337a5/README.md
[4]: https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/bc2dc30d28a42abdb6db09812ceaf9b30d381cc3/tools/chameleon/speed/table.md
[5]: https://github.com/parthDOOM/escapement/blob/2d7987a3d1c85ea2be36579b974bfd599c045d5f/fpga/esp32/README.md
[6]: https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/docs/results.md
[7]: https://github.com/parthDOOM/escapement/blob/2d7987a3d1c85ea2be36579b974bfd599c045d5f/fpga/tangprimer25k/README.md
[8]: https://github.com/NotCleo/JS-PE/blob/98e6bea8eb44b424ee627eda4a27ece84355b01d/README.md
[9]: https://github.com/josusanmartin/wirelingo/blob/1979e4cb94c25347b3cf7331208c77603f3f3281/docs/info.md
[10]: https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/README.md
[11]: https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/README.md
[12]: https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/README.md
[13]: https://github.com/membaye/moiraitest/blob/92598fd88ab57ee8d4ea344c76c650b0105db395/README.md
[14]: https://github.com/thomasgilbert481/tt_um_loom/blob/48c6a5d7ef1121d659829f6987852efcf1ac4fec/README.md
[15]: https://github.com/MarcosAsh/protocol-emulator/blob/7cba4d36e0e73b7f309a75f43bc9c4984e66ebc3/README.md
[16]: https://github.com/estirner/fermata/blob/67b98795d9cc18f1a04cd7f6ee03481fec8c79e3/flex/RESULTS.md
[17]: https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md
[18]: https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/bc2dc30d28a42abdb6db09812ceaf9b30d381cc3/docs/recordings.md
[19]: https://github.com/parthDOOM/escapement/blob/2d7987a3d1c85ea2be36579b974bfd599c045d5f/docs/15-POWER.md
<!-- end best -->

## Rates beside other programs

All 14 slots take turns, so a thread computes 4.7 times slower once 13 others never rest, while a burst which has started keeps its pace. [Run 52806981127](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52806981127) plays our benchmarks on a copy of our source where each free slot takes its turn as if a program computed there without rest. We changed `jtag_tap.s` later, and [run 52903719527](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52903719527) gives both JTAG rates again.

| benchmark | alone | beside 13 busy threads | program beside these |
|---|---|---|---|
| uart send | 30 Mbaud | 3.75 Mbaud | [uart_any_tx.s](../programs/uart_any_tx.s) |
| uart receive | 12 Mbaud | 12 Mbaud | [uart_fast_rx.s](../bench/uart_fast_rx.s), from tape |
| spi controller | 30 MHz | 30 MHz | [spi_fast.s](../bench/spi_fast.s) |
| spi target | 18 MHz | 10 MHz | [flash_guess.s](../programs/flash_guess.s) |
| i2c controller | 2.14 MHz | 0.741 MHz | [i2c_multi.s](../programs/i2c_multi.s) |
| i2c target | 1.2 MHz | 0.3 MHz | [i2c_eeprom.s](../programs/i2c_eeprom.s) |
| can | 1.25 Mbit/s | 0.25 Mbit/s | [can.s](../programs/can.s) |
| jtag host | 20 MHz | 20 MHz | [jtag_fast.s](../bench/jtag_fast.s) |
| jtag target | 2.5 MHz | 0.5 MHz | [jtag_tap.s](../programs/jtag_tap.s) |
| swd host | 15 MHz | 15 MHz | [swd_fast.s](../bench/swd_fast.s) |
| swd target | 4 MHz | 1 MHz | [swd_target.s](../programs/swd_target.s) |

A program which computes ahead of its edges loses nothing, and one which answers an outside clock step by step loses most. Two rates alone come from other programs, `uart_fast.s` and `jtag_tap_fast.s`, and beside 13 busy threads `uart_fast.s` sends wrong bytes at each of its four rates from 15 to 60 Mbaud.

## Counted apart

Two teams measured different things in these benchmarks, so neither is ahead.

<!-- apart -->
| benchmark | ours | best of others |
| --- | --- | --- |
| naming | our chip names a protocol, each wire and a rate alone, on wires in an unknown order | a PC finds a random line code and a rate in what a chip recorded after a hint with a first byte |
| recordings | 2 to 6 s of each recording go into our chip unchanged, and our chip only listens | 250 ms of a uart and shortened silences go in, and a chip also answers as a device |
| first run | 33 protocols without a program of ours, counted by whether a first program changed after its first test | 24 exchanges written with a simulator at hand, counted at a first run on a board |
| last run | 33 protocols without a program of ours | 16 known protocols and 32 invented ones |
| decoders | every protocol decoder of one version of this library, while 33 of these protocols got a program after our source was frozen | a list of 82 protocols, each drawn, programmed and read after its chip was final |
<!-- end apart -->

## Where we are behind

| benchmark | why |
|---|---|
| host link | one wire each way at a sixth of our clock, and [isa.md](isa.md#host-port) allows an eighth, while Wirelingo moves four wires on each of its clocks |
| output step, input step | an edge of ours sits on a grid of one clock, while these designs delay an edge inside one clock with a row of gates |
| programs | Loom counts more small programs |
| clock | we stopped once our layout met 60 MHz with 0.8 ns to spare, while Moirai compared more than 80 layouts for speed |
| cells | 14 threads need more room than two engines |
| power | a clock feeds all 14 threads at all times, so 8.85 of 8.89 mW flow with nothing to do |

## Power

| load | clock | power |
|---|---|---|
| no thread runs | 50 MHz | 8.85 mW |
| one thread sends a uart at 115200 baud | 50 MHz | 8.89 mW |
| one thread sends a uart at 115200 baud | 60 MHz | 10.67 mW |
| 14 threads compute with no pause | 60 MHz | 17.44 mW |
| activity assumed on every net | 60 MHz | 37.8 mW |

[Run 52340811609](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52340811609) simulates gates of our [layout 52296436414](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52296436414) for 200 us of each load and adds up what every net does at a typical corner, but a last line comes from a layout report, whose tools assume how often a net changes.

## How to repeat a number

```
pip install -r test/requirements.txt
python3 bench/run.py --only "jtag target,swd host"
python3 bench/run.py
python3 bench/table.py bench/rates.csv --into docs/benchmarks.md
```

An outside model of each other end checks every bit, and a setting counts once all tries at this setting and at every slower one pass.

`test_flash` in [run 52718733059](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52718733059) gives same first answer times as our table, 51 to 67 ns with four guesses, 34 to 50 ns with one thread which branches on each bit and 367 to 383 ns with one which waits. This branching thread stops at 7.21 MHz and four guesses at 11.49 MHz, see [architecture.md](architecture.md#gain-from-guessing).

[benchmarks.csv](benchmarks.csv) holds every number we found with a link to its source, among these all numbers of 14 other teams at one fixed commit each, read on December 28, 2026, known parts such as RP2040, our numbers with 10 ns more in each pad and a first setting which fails.
