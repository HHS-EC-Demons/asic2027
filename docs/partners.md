# Partners by other people

We wrote our programs and also our models of each partner, so one mistake may stand in both. Here software and Verilog of other people play our chip's other side. All of this is simulation of our Verilog, and [board.md](board.md) tells which real parts our chip has met.

## Software

| Our program | Partner | What happened | Run |
|---|---|---|---|
| `eth`, Ethernet | Linux with `ping` and ARP | 180 of 180 pings come back, with 0, 1, 56, 99 and 212 bytes, and Linux finds each checksum right | [52734993604](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52734993604) |
| `usb_kbd`, USB at low speed | Linux with its USB core and its keyboard driver | Linux names a keyboard, reads "hello from our chip" and turns a light on | [52734993604](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52734993604) |
| `ps2_device`, PS/2 | Linux with its keyboard driver `atkbd` | same, after 9 bytes from Linux which our chip answers in 118 to 128 ms, where Linux allows 200 ms | [52734993604](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52734993604) |
| `jtag_tap`, JTAG | OpenOCD 0.12.0, a stock debugger | finds two of our chips on one chain without a hint and makes 80 of 80 scans with none wrong | [52734993604](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52734993604) |

Neither Linux nor OpenOCD can touch wires of a simulated chip, so a script of ours stands in between and turns their requests into levels.

| Script | What comes from Linux or OpenOCD | What our script adds |
|---|---|---|
| [network.py](../partners/network.py) | whole frames | preamble, check sequence and Manchester code, with edges which stray by up to 3 ns |
| [usb_keys.py](../partners/usb_keys.py) | each request to a device | tokens, stuffed bits and checks of a USB host |
| [ps2_keys.py](../partners/ps2_keys.py) | each byte to a keyboard | clock and data of a PS/2 port |
| [debugger.py](../partners/debugger.py) | each level of tck, tms and tdi | nothing |

A partner which takes any answer would show nothing. So we planted a mistake in each of three programs, and then 10 of 10 pings got no answer, and Linux made no USB keyboard and no PS/2 keyboard.

## Verilog

Here each bit on a wire comes from code of other people, and only a driver for its registers is ours.

| Our program | Partner | What happened |
|---|---|---|
| `can`, CAN | [CAN controller](https://github.com/freecores/can) by Igor Mohor | frames go both ways at 125, 250, 500 and 1,000 kbit/s with clocks 0.5% apart, and our chip also finds each rate by itself. If both start on one bit, a lower id wins each of 17 times. 14 spoiled frames come again, each once |
| `usb_kbd` and `usb_fs_kbd`, USB keyboards | [USB host](https://github.com/freecores/usbhostslave) by Steve Fielding | this host finds both keyboards, at low and at full speed, with clocks 0.25% apart, each way |
| `usb_host`, USB | USB device by Steve Fielding, with a small mouse program of ours | our host finds this mouse and reads its moves, with clocks 0.25% apart, each way |

## What this does not show

- No cable, no pad and no noise takes part, and each partner has a perfect clock, only a little off.
- For USB, PS/2 and Ethernet through Linux our script knows how bits look on wires, so a mistake about bits could still hide there. Verilog of other people closes this gap only for protocols of our second table.
- Code of other people has faults too. After an error inside a frame this CAN controller stores 8 bytes of a next frame turned by some places, so our test turns these back.

## Run it

```
sudo apt-get install -y iverilog openocd
pip install -r test/requirements.txt
partners/build.sh                                    # our Verilog as a program, needs docker
sudo modprobe -a vhci-hcd usbhid hid-generic evdev
sudo python3 partners/usb_keys.py "hello from our chip"
python3 partners/debugger.py

git clone https://github.com/freecores/can core
cd partners/cores && make WHO=can
```

[partners.yaml](../.github/workflows/partners.yaml) and [cores.yaml](../.github/workflows/cores.yaml) hold all other commands and a fixed commit of each partner. We copied no line of these into our repo.
