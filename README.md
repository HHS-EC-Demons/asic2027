# asic2027

Reprogrammable chip for wire protocols, built for Tiny Tapeout on IHP CMOS5L

## Install

```
sudo apt-get install -y iverilog
pip install -r test/requirements.txt
```

## Commands

```
cd test
make -B              # simulate
make -B GATES=yes    # simulate final gates, needs gate_level_netlist.v
```
