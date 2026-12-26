# asic2027

A protocol chip whose threads split into rival guesses, so an unknown wire names its own protocol, built for Tiny Tapeout on IHP CMOS5L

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
cd test && make -B GATES=yes                                 # final gates, needs gate_level_netlist.v
cd formal && sby -f core.sby prove                           # proofs, needs oss-cad-suite
python3 formal/plant.py                                      # plant bugs, each must break a proof
```
