# asic2027

A protocol emulator for Tiny Tapeout on IHP CMOS5L, where 14 small programs share one 60 MHz processor and a new protocol needs only a new program

![Eight copies of one thread each try one rate on a message, seven end and one is left with every letter](docs/rates.svg)

Each program reads and moves wires on exact clocks. When nobody knows what some wires carry, one program splits into up to 14 copies with one guess each, about a protocol, a wire or a rate. Hardware ends a copy within one clock once a wire proves a guess false, and a copy with rivals never reaches a pin.

Try our chip in [your browser](https://asic2027.netlify.app), or begin with a [tour of ten minutes](docs/tour.md).

| Result | What this means | Shown on |
|---|---|---|
| **33&nbsp;of&nbsp;33** | protocols we had no program for run with our source frozen, [protocols](docs/protocols.md) | source, gates |
| **962&nbsp;of&nbsp;1,000** | protocols which a public lottery drew work in both roles, 38 stop at a timing limit and none is wrong, after 947, 50 and 3 in a first draw, [invented](docs/invented.md) | source |
| **951&nbsp;of&nbsp;1,000** | protocols from one more public draw work between two of our chips inside one FPGA at a first try, 49 stop at a limit and none is wrong, [board](docs/board.md#result-of-two-chips-on-a-real-board) | FPGA board |
| **946&nbsp;of&nbsp;1,000** | protocols from another draw, which our chip records on three boards, get learned by a program on a host, and our chip then speaks on either side. 42 stop at a limit, 11 fail and our learner crashed on 1, [board](docs/board.md#result-of-this-draw) | FPGA board |
| **11,272&nbsp;of&nbsp;11,520** | hidden devices of UART, SPI, I2C, USB, Ethernet, JTAG, SWD, PS/2 and CAN get a right name, 246 get none and 2 a wrong one. A public lottery drew these cases after our program and our chip were final, [signals](docs/signals.md) | source |
| **169&nbsp;of&nbsp;308** | recordings of real devices by 81 strangers got a right name at a first try, 131 none and 8 a wrong one, [signals](docs/signals.md) | source |
| **8&nbsp;protocols** | at once, UART, SPI, I2C, PS/2, SWD, JTAG, an LED strip and a motor encoder, on all 19 wires for 6.8 ms with no wrong byte and no late event, [protocols](docs/protocols.md) | source, gates |
| **180&nbsp;of&nbsp;180** | pings of stock Linux come back over 10BASE-T Ethernet, and OpenOCD and five cores by other people swap data with our chip, [partners](docs/partners.md) | source |
| **30&nbsp;of&nbsp;30** | checks pass on a public board in our eighth run, with OpenOCD, a flash and seven Linux drivers, [board](docs/board.md) | FPGA board |
| **1,746&nbsp;of&nbsp;1,746** | planted mistakes which change something anybody can read get caught by a test or a proof, out of 1,902 changes of one symbol each, [faults](docs/faults.csv) | source, proof |
| **Any&nbsp;program** | keeps a copy with rivals away from every pin, proven for all 14 threads, and a second chip in [Hardcaml](docs/hardcaml.md) is proven equal to ours | proof |
| **60&nbsp;MHz** | for all 14 threads in Tiny Tapeout's flow and precheck, [architecture](docs/architecture.md) | layout |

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
