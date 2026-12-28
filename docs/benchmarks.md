# Benchmarks

Numbers of our chip come from simulation of our Verilog or from our layout and none comes from a board, while many numbers of other teams do. A higher number is better for rates, counts, shares and clock, and a lower number is better for times, steps, edges moved, cells and power.

<!-- best -->
Ours is ahead in 9 benchmarks, another design is ahead in 12, 3 are level and 2 are counted apart. Rates and times of ours come from [run 52246498460](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460).

| benchmark | ours | best of others | ahead |
| --- | --- | --- | --- |
| uart send | 20 Mbaud, 15 bytes with no gap read by receivers 2% off | 7.5 Mbaud, fastest setting whose test passes, [Chameleon][1] in simulation | ours |
| uart receive | 8.57 Mbaud, 14 bytes with no gap from a sender at same rate | 3.75 Mbaud, fastest setting whose test passes, [Chameleon][1] in simulation | ours |
| uart on one clock | not measured | 30 Mbaud, one chip talks to itself on one clock, [Chameleon][1] in simulation |  |
| spi controller | 30 MHz, bytes both ways in four modes by two threads | 25 MHz, its highest rate, [Four harts][2] in simulation | ours |
| spi target | 18 MHz, answers fast read of a flash | 5.9 MHz, its highest rate, [Four harts][2] in simulation | ours |
| quad spi | 30 Mbit/s, reads and writes a flash on four wires | 60 Mbit/s, four wires at 15 MHz with a flash chip, [PRISM][3] on an FPGA | theirs |
| i2c controller | 2.4 MHz, a memory answers and no byte is wrong | 1.67 MHz, fastest setting whose test passes, [Chameleon][1] in simulation | ours |
| i2c by its standard | not measured | 0.625 MHz, fastest which keeps every time of its standard, [Chameleon][4] in simulation |  |
| i2c target | 1.2 MHz, answers as a memory of 256 bytes | 0.833 MHz, safe at every phase of its clock, [Chameleon][1] in simulation | ours |
| can | 1.25 Mbit/s, hears frames of senders 0.5% off | 1 Mbit/s, fastest setting whose test passes, [Chameleon][1] in simulation | ours |
| usb | 12 Mbit/s, a keyboard at full speed answers its host | 12 Mbit/s, host and device on two engines, [Vernier 64][5] on an FPGA | same |
| ethernet | 10 Mbit/s, sends frames of 14 to 256 bytes | 10 Mbit/s, sent 20 of 20 frames and received 25 of 25, [Escapement][6] on an FPGA | same |
| jtag host | 6.67 MHz, scans of two devices, tck low longer than high | 10 MHz, read a Zynq chip, [PRISM][3] on an FPGA | theirs |
| jtag target | 1.25 MHz, scans of a chain | 1.7 MHz, a debug probe started 100 of 100 times, [Four harts][2] on an FPGA | theirs |
| swd host | 5.45 MHz, reads and writes of a port, a pause may stretch its clock | 8.3 MHz, its highest rate, [Cleo][7] in simulation | theirs |
| swd target | 4 MHz, reads and writes by a probe | 1.2 MHz, its highest rate, [Four harts][2] in simulation | ours |
| host link | 10 Mbit/s, random words written then read back | 199.9 Mbit/s, bursts of 4096 words on four wires, [Wirelingo][8] in simulation | theirs |
| answer | 33.4 to 50.0 ns, armed before an edge comes beside 13 busy threads | 70 to 90 ns, 3 to 4 clocks from an input edge to an output edge, [Cleo][7] in simulation | ours |
| aimed answer | not measured | 20 ns, a reply aimed ahead of a clock edge, [Four harts][2] on an FPGA |  |
| output step | 16.7 ns, least change of a pulse | 0.23 ns, typical corner of its layout, [Vernier 256][9] in a layout | theirs |
| input step | 16.6 ns, spread of measured times of an edge | 0.4 ns, step of an edge time, [Vernier 64][10] in a layout | theirs |
| reload | 0 edges, 20 reloads beside two waves and a uart, edges moved | 0 clocks, no edge of a sound moved during five reloads, [Lyrebird][11] in a layout | same |
| programs at once | [14](../src/top.v), threads on one shared pipeline | 16, threads on one shared pipeline, [Moirai][12] | theirs |
| programs | [153](../programs), programs | 341, programs, [Loom][13] | theirs |
| first run | [13 of 33](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52057428225), unfamiliar protocols before any test had run | 24 of 24, invented exchanges, [protocol-emulator][14] on an FPGA | counted apart |
| last run | [33 of 33](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52068053287), unfamiliar protocols after repairs | 48 of 48, 16 known and 32 invented, [Lyrebird][11] in simulation | counted apart |
| naming | not measured | 400 of 400, random line codes named by a PC, [Tessera][15] in simulation |  |
| recordings | not measured | 373 of 407, knows which protocol and hears all that sigrok hears, [Chameleon][16] in simulation |  |
| faults | not measured | 3229 of 3474, 245 change nothing, [Lyrebird][11] in simulation |  |
| clock | [61.8 MHz](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52062377432), slow corner and 93.1 typical | 62.5 MHz, slow corner, [Tessera][15] in a layout | theirs |
| cells | [37581](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52062377432), standard cells | 32312, standard cells, [Vernier 64][10] in a layout | theirs |
| power | [8.22 mW](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52253765321), sends a uart at 50 MHz as Escapement does, since 48.5 mW in our layout report assume activity on every net and compare with no other design | 4.36 mW, sends a UART at 50 MHz, [Escapement][17] in a layout | theirs |

[1]: https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/a20d1d2931cbd54cdab3b4ef4365dbd291ae78cf/docs/rates.md
[2]: https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/bd5d526ea1f721be21348275982ec994df6a02ed/README.md
[3]: https://github.com/kdp1965/ihp-um-janestreet-prism/blob/68813dc522ed5ebc8d444b954d896bddd7d337a5/README.md
[4]: https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/a20d1d2931cbd54cdab3b4ef4365dbd291ae78cf/tools/chameleon/speed/table.md
[5]: https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/docs/results.md
[6]: https://github.com/parthDOOM/escapement/blob/e16189eda4dc987ab72d5406f293320d560e6330/README.md
[7]: https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md
[8]: https://github.com/josusanmartin/wirelingo/blob/1979e4cb94c25347b3cf7331208c77603f3f3281/docs/info.md
[9]: https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/README.md
[10]: https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/README.md
[11]: https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/README.md
[12]: https://github.com/membaye/moiraitest/blob/2c566a866dd92d2035681e923d59c70a3a215380/README.md
[13]: https://github.com/thomasgilbert481/tt_um_loom/blob/0bfc4f57db540155502611481ad1000be21f28ee/README.md
[14]: https://github.com/MarcosAsh/protocol-emulator/blob/c78e5417ae3473abd44fbd64c5d9238e17cc6516/README.md
[15]: https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md
[16]: https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/a20d1d2931cbd54cdab3b4ef4365dbd291ae78cf/docs/recordings.md
[17]: https://github.com/parthDOOM/escapement/blob/e16189eda4dc987ab72d5406f293320d560e6330/docs/00-WRITEUP.md
<!-- end best -->

## Counted apart

Two teams measured different things in these benchmarks, so neither is ahead.

<!-- apart -->
| benchmark | ours | best of others |
| --- | --- | --- |
| naming | our chip names a protocol, each wire and a rate alone, on wires in an unknown order | a PC finds a random line code and a rate in what a chip recorded after a hint with a first byte |
| recordings | our chip gets no protocol, no wires and no rate, and a recording counts once all three have a true name | a program for a known protocol is loaded, and a recording counts once no message is lost |
| first run | 33 protocols without a program of ours, counted before any test had run | 24 exchanges written with a simulator at hand, counted at a first run on a board |
| last run | 33 protocols without a program of ours | 16 known protocols and 32 invented ones |
<!-- end apart -->

## Where we are behind

| benchmark | why |
|---|---|
| host link | one wire each way at a sixth of our clock, while Wirelingo moves four wires on each of its clocks |
| output step, input step | an edge of ours sits on a grid of one clock, while these designs delay an edge inside one clock with a row of gates |
| programs at once | Moirai has 16 threads, and 16 of ours found no room for wires on our tiles |
| programs | Loom counts more small programs |
| first run | 20 of 33 had a mistake in a program or in a test of ours, and all passed after 1 to 3 runs |
| recordings | Chameleon knows which protocol a recording holds, while ours first has to find protocol, wires and rate |
| clock | our layout aims at 60 MHz and has 0.5 ns left at its slowest corner |
| cells | 14 threads need more room than two engines |
| power | a clock feeds all 14 threads at all times, so 8.17 of 8.22 mW flow with nothing to do |

## Power

| load | clock | power |
|---|---|---|
| no thread runs | 50 MHz | 8.17 mW |
| one thread sends a uart at 115200 baud | 50 MHz | 8.22 mW |
| one thread sends a uart at 115200 baud | 60 MHz | 9.86 mW |
| 14 threads compute with no pause | 60 MHz | 16.36 mW |
| activity assumed on every net | 60 MHz | 48.5 mW |

[Run 52253765321](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52253765321) simulates gates of our [layout 52062377432](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52062377432) for 200 us of each load and adds up what every net does at a typical corner, but a last line comes from a layout report, whose tools assume how often a net changes.

## How to repeat a number

```
pip install -r test/requirements.txt
python3 bench/run.py --only "jtag target,swd host"
python3 bench/run.py
python3 bench/table.py bench/rates.csv --into docs/benchmarks.md
```

An outside model of each other end checks every bit, and a setting counts once all tries at this setting and at every slower one pass.

[benchmarks.csv](benchmarks.csv) holds every number we found with a link to its source, among these all numbers of 14 other teams at one fixed commit each, known parts such as RP2040, our numbers with 10 ns more in each pad and a first setting which fails.
