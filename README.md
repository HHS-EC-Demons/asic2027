# asic2027

A protocol chip which names an unknown wire by guessing, built for Tiny Tapeout on IHP CMOS5L

![Eight copies of one thread each try one rate on a message, seven end and one is left with every letter](docs/rates.svg)

One thread splits into up to 14 copies, and each copy holds one guess about a protocol, a wire or a rate. Hardware removes a copy within one clock once a wire proves a guess false, and a copy with rivals never reaches a pin.

Try our chip in [your browser](https://asic2027.netlify.app), or begin with a [tour of ten minutes](docs/tour.md).

| Result | What this means | Shown on |
|---|---|---|
| **10,282&nbsp;of&nbsp;10,560** | hidden devices of UART, SPI, I2C, USB, Ethernet, JTAG, SWD, PS/2 and CAN, on four wires in any order, get a right name, 278 get none and none a wrong one. A public lottery drew these cases after our program was final, and in a first lottery an older program named 8,475 of 8,640 right and 1 wrong, [signals](docs/signals.md) | source |
| **8,640&nbsp;of&nbsp;8,640** | cases of our first lottery, with up to 4,096 changes each, get our simulation's answer from a real FPGA at 60 MHz in each of four runs, and 8,625 to 8,638 do where two wires cross real pins, [board](docs/board.md) | FPGA board |
| **30&nbsp;of&nbsp;30** | checks pass on a public board in our eighth run, where OpenOCD, a flash and seven Linux drivers talk with our chip, [board](docs/board.md) | FPGA board |
| **9&nbsp;of&nbsp;9** | checks pass at a first try on a real Tiny Tapeout demo board, with a copy of 2 threads at 12 MHz in its FPGA, [day one](docs/demoboard.md#a-small-copy-on-a-real-demo-board) | demo board |
| **33&nbsp;of&nbsp;33** | protocols we had no program for run with our source frozen, [protocols](docs/protocols.md) | source, gates |
| **962&nbsp;of&nbsp;1,000** | protocols which a public lottery drew work in both roles, 38 stop at a timing limit and none is wrong, after 947, 50 and 3 in a first draw, [invented](docs/invented.md) | source |
| **946&nbsp;of&nbsp;1,000** | languages from another public draw, which our chip hears on three real boards, a program on a host learns from this recording alone, and our chip then speaks on either side. 42 stop at a limit of our compiler, 11 fail and our learner crashed on 1, [board](docs/board.md#result-of-this-draw) and [Lab](https://asic2027.netlify.app/lab.html#view=invent&learn=1&seed=7) | FPGA board |
| **951&nbsp;of&nbsp;1,000** | protocols from one more public draw, which two of our chips speak with each other inside one FPGA at a first try, 49 stop at a limit of our compiler and none is wrong, [board](docs/board.md#result-of-two-chips-on-a-real-board) | FPGA board |
| **8&nbsp;protocols** | at once on one chip, UART, SPI, I2C, PS/2, SWD, JTAG, an LED strip and a motor encoder, where nine programs talk for 6.8 ms on all 19 wires with no wrong byte and no late event, [protocols](docs/protocols.md) | source, gates |
| **105&nbsp;talks** | between two of our chips in your browser, with programs you can edit, and both chips speak in 61 of these, [Lab](https://asic2027.netlify.app/lab.html#view=programs) | source |
| **180&nbsp;of&nbsp;180** | pings of stock Linux come back over 10BASE-T Ethernet, Linux takes our chip for a USB and a PS/2 keyboard, and OpenOCD and five cores by other people swap data with our chip, [partners](docs/partners.md) | source |
| **136&nbsp;of&nbsp;136** | cases for all 123 protocol decoders of sigrok read our pins as we meant, word by word, [catalogue](docs/catalogue.md) | source, gates for 48 cases |
| **11.49&nbsp;MHz** | for an SPI flash with four guesses, against 7.21 MHz with our best single thread and 2.84 MHz with one which waits for a whole command, [benchmarks](docs/benchmarks.md) | source, gates with all wire delays |
| **169&nbsp;of&nbsp;308** | fresh recordings by 81 strangers got a right name, 131 none and 8 a wrong one, and 207, 100 and 1 do since we tuned our program on these, [signals](docs/signals.md) | source |
| **1,746&nbsp;of&nbsp;1,746** | planted mistakes which change something anybody can read get caught by a test or a proof, out of 1,902 changes of one symbol each, [faults](docs/faults.csv) | source, proof |
| **Any&nbsp;program** | keeps a copy with rivals away from every pin, proven for all 14 threads and a run of any length, and a second chip in [Hardcaml](docs/hardcaml.md) is proven equal to ours | proof |
| **60&nbsp;MHz** | for all 14 threads in Tiny Tapeout's flow and precheck | layout |

Source and gates here are simulations, gates come from our finished layout, and [a proof](formal/equal.py) shows both equal for any input. No chip is made yet. Read about [architecture](docs/architecture.md), [instructions](docs/isa.md), our [assembler](docs/assembler.md), [languages in ten lines](docs/describe.md), [day one](docs/demoboard.md) with a finished chip, [mistakes](docs/mistakes.md) with what found each, and [public draws](docs/draws.md) with when our rules were on GitHub.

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
python3 tools/draws.py                                       # when GitHub got our rules of each public draw
python3 demoboard/pack.py                                    # files for a finished chip on a demo board
```
