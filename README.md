# asic2027

A protocol chip which names an unknown wire by guessing, built for Tiny Tapeout on IHP CMOS5L

![Eight copies of one thread each try one rate on a message, seven end and one is left with every letter](docs/rates.svg)

One thread splits into up to 14 copies, and each copy holds one guess about a protocol, a wire or a rate. Hardware removes a copy within one clock once a wire proves a guess false, and no copy can change a pin while a rival is left.

| We tried | We saw |
|---|---|
| UART, SPI, I2C, USB, Ethernet, JTAG, SWD, PS/2 and CAN on four wires in any order, with name, wires and rate unknown | one program names all nine, `programs/nine.s` |
| A silent debug port, flash and sensor on eight wires in random order | one program talks to all three and names each wire, `programs/probe.s` |
| 33 protocols we had no program for, with our source frozen | 33 of 33 work, `docs/protocols.md` |
| Low speed USB and 10BASE-T Ethernet on chip | a keyboard, a host and a node which answers ping |
| An SPI flash with six answers prepared before a command ends | 11.49 MHz, against 2.84 MHz with one thread |
| A proof on whether a wrong guess can reach a pin | never, for a run of any length with 4 slots |
| Tiny Tapeout flow and precheck | pass at 60 MHz |

Hide a signal from this chip in your browser at https://asic2027.netlify.app/lab.html, or read about [architecture](docs/architecture.md), [instructions](docs/isa.md), our [assembler](docs/assembler.md) and [protocols](docs/protocols.md).

## Install

```
sudo apt-get install -y iverilog
pip install -r test/requirements.txt
```

## Commands

```
python3 tools/asm.py programs/uart_tx.s                      # assemble a program
cd test && make -B                                           # basic tests
cd test && make -B COCOTB_TEST_MODULES=test_identify         # name unknown devices
cd test && make -B COCOTB_TEST_MODULES=test_nine             # name nine protocols
cd test && make -B COCOTB_TEST_MODULES=test_probe            # find silent devices
cd test && make -B GATES=yes                                 # final gates, needs gate_level_netlist.v
cd formal && sby -f core.sby prove                           # proofs, needs oss-cad-suite
python3 formal/plant.py                                      # plant bugs, each must break a proof
python3 tools/claims.py                                      # compare our numbers with logs of their runs
```
