# asic2027

A protocol chip which names an unknown wire by guessing, built for Tiny Tapeout on IHP CMOS5L

![Eight copies of one thread each try one rate on a message, seven end and one is left with every letter](docs/rates.svg)

One thread splits into up to 14 copies, and each copy holds one guess about a protocol, a wire or a rate. Hardware removes a copy within one clock once a wire proves a guess false, and a copy with rivals never reaches a pin.

| We tried | We saw | Shown on |
|---|---|---|
| 33 protocols we had no program for, with our source frozen | 33 of 33 work, `docs/protocols.md` | source, gates |
| All 123 protocol decoders in sigrok's public library, reading pins of our chip | 136 of 136 cases agree word by word, `docs/catalogue.md` | source, gates for 48 cases |
| UART, SPI, I2C, USB, Ethernet, JTAG, SWD, PS/2 and CAN on four wires in any order, with name, wires and rate unknown | one program names 8,475 of 8,640 right, 164 get no name and 1 a wrong one, in cases a public lottery drew after this program was final, `docs/signals.md` | source |
| Our chip inside a real FPGA at 60 MHz, on a public board | 29 of 29 checks pass in our seventh run, where OpenOCD fills and reads memory behind our chip, Linux drivers take our chip for an EEPROM, two thermometers, four remotes and a knob, and 36 of 36 played senders of nine protocols get a right name, `docs/board.md` | FPGA board |
| Those 8,640 lottery cases again on this real FPGA, up to 4,096 changes of each | in each of three runs all 8,640 answers equal our simulation in name, wires, rate and every word, and 8,625 to 8,638 do where two wires cross real pins, `docs/board.md` | FPGA board |
| 1,000 protocols drawn by a public lottery, played once | 962 work in both roles, 38 stop at a timing limit and none is wrong, where a first draw with an older compiler had 947, 50 and 3, `docs/invented.md` | source |
| 320 recordings of real devices, made by other people | 195 right, 2 wrong and 123 without a name at first, then 212, 0 and 108 after tuning on all 320, `docs/signals.md` | source |
| 308 fresh recordings from 81 strangers, played once after this program was final | 169 right, 8 wrong and 131 without a name, `docs/signals.md` | source |
| Eight protocols at once on one chip, each with an outside partner | nine programs talk for 6.8 ms on all 19 wires, with no wrong byte and no late event, and each keeps its rate beside threads which never rest, `docs/protocols.md` | source, gates |
| 105 talks between two of our chips, each with a program of its own | every word arrives as said, both chips speak in 61 of these, and in one of them eight protocols at once, https://asic2027.netlify.app/lab.html#view=programs | source |
| Stock Linux, OpenOCD and Verilog by other people as partners of our simulated chip | Linux gets 180 of 180 pings back and takes our chip for a USB and a PS/2 keyboard, OpenOCD works with our chip over JTAG and SWD, and five cores for CAN, JTAG, USB, PS/2 and Ethernet swap data with our chip, `docs/partners.md` | source, FPGA circuit for SWD |
| A silent debug port, flash and sensor on eight wires in random order | one program talks to all three and names each wire, `programs/probe.s` | source, gates |
| Low speed USB and 10BASE-T Ethernet on chip | a keyboard, a host, and a node which answers ping and sends again after a crash | source, gates |
| An SPI flash with answers prepared before a command ends | 11.49 MHz, against 7.21 MHz with our best single thread and 2.84 MHz with one which waits for a whole command | source, gates with all wire delays |
| A proof for any program and a run of any length, with all 14 threads | a copy with rivals never reaches a pin | proof |
| 1,902 mistakes planted in our source, one symbol at a time | 1,746 change something anybody can read, and a test or a proof catches each of these, `docs/faults.csv` | source, proof |
| Our chip written a second time, in Hardcaml | proven equal to our Verilog and to our finished gates, for any input and from any state, `docs/hardcaml.md` | proof |
| Tiny Tapeout flow and precheck | pass at 60 MHz with 14 threads | layout |

Source and gates here are simulations, gates come from our finished layout, and [a proof](formal/equal.py) shows both equal for any input. Begin with a [tour of ten minutes](docs/tour.md), hide a signal from this chip in your browser at https://asic2027.netlify.app/lab.html, make up a language for two of these chips at https://asic2027.netlify.app/lab.html#view=invent, or read about [architecture](docs/architecture.md), [instructions](docs/isa.md), our [assembler](docs/assembler.md), [protocols](docs/protocols.md), [benchmarks](docs/benchmarks.md) beside other designs, [day one](docs/demoboard.md) with a finished chip and [mistakes](docs/mistakes.md) with what found each.

## Install

```
sudo apt-get install -y iverilog
pip install -r test/requirements.txt
```

## Commands

```
python3 tools/asm.py programs/uart_tx.s                      # assemble a program
python3 tools/pace.py programs/uart_tx.s                     # how fast a program may run
python3 tools/join.py programs/eight.txt                     # several programs on one chip
python3 tools/describe.py invented/probe.txt controller      # ten lines become a program
cd test && make -B                                           # basic tests
cd test && make -B COCOTB_TEST_MODULES=test_identify         # name unknown devices
cd test && make -B COCOTB_TEST_MODULES=test_nine             # name nine protocols
cd test && make -B COCOTB_TEST_MODULES=test_probe            # find silent devices
cd test && make -B GATES=yes                                 # final gates, needs gate_level_netlist.v
cd formal && sby -f core.sby prove                           # proofs, needs oss-cad-suite
python3 formal/plant.py                                      # plant bugs, each must break a proof
python3 tools/claims.py                                      # compare our numbers with logs of their runs
python3 demoboard/pack.py                                    # files for a finished chip on a demo board
```
