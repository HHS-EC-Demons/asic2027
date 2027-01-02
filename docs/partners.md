# Partners by other people

We wrote our programs and also our models of each partner, so one mistake may stand in both. Here software and Verilog of other people play our chip's other side. All of this is simulation. Over real wires of an FPGA board our chip has met OpenOCD's SWD and seven Linux drivers too, `at24`, `w1_therm`, `dht11`, `gpio-ir`, `gpio-ir-tx`, `ws2812-pio` and `rotary-encoder`, and [board.md](board.md) lists each real part.

## Software

| Our program | Partner | What happened | Run |
|---|---|---|---|
| `eth`, Ethernet | Linux with `ping` and ARP | 180 of 180 pings come back, with 0, 1, 56, 99 and 212 bytes, and Linux finds each checksum right | [53336237384](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53336237384) |
| `usb_kbd`, USB at low speed | Linux with its USB core and its keyboard driver | Linux names a keyboard, reads "hello from our chip" and turns a light on | [53336237384](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53336237384) |
| `ps2_device`, PS/2 | Linux with its keyboard driver `atkbd` | same, after 9 bytes from Linux, and GitHub's computer simulates each answer within 110 ms, where Linux allows 200 ms | [53336237384](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53336237384) |
| `jtag_tap`, JTAG | OpenOCD 0.12.0, a stock debugger | finds two of our chips on one chain without a hint and makes 80 of 80 scans with none wrong | [53336237384](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53336237384) |
| `swd_mem`, SWD | OpenOCD at commit [3afb6b9](https://github.com/openocd-org/openocd/commit/3afb6b9124348ddcf9937990b5468fbe36e496a6) | reads our id, switches our power on, then writes and reads 32 bytes with none wrong, on a circuit read back from [an FPGA design](board.md) | [52706516143](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52706516143) |
| `nec_tx`, `rc5_tx`, `rc6_tx` and `sirc_tx`, infrared remotes | Linux with its decoders | 40 of 40 codes get a right name, also while all four decoders listen | [52725322391](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52725322391) |
| `nec_rx`, `rc5_rx`, `rc6_rx` and `sirc_rx`, infrared receivers | Linux with its encoders | 40 of 40 codes come through | [52725322391](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52725322391) |

Neither Linux nor OpenOCD can touch wires of a simulated chip, so a script of ours stands in between and turns their requests into levels.

| Script | What comes from Linux or OpenOCD | What our script adds |
|---|---|---|
| [network.py](../partners/network.py) | whole frames | preamble, check sequence and Manchester code, with edges which stray by up to 3 ns |
| [usb_keys.py](../partners/usb_keys.py) | each request to a device | tokens, stuffed bits and checks of a USB host |
| [ps2_keys.py](../partners/ps2_keys.py) | each byte to a keyboard | clock and data of a PS/2 port |
| [debugger.py](../partners/debugger.py) | each level of tck, tms and tdi | nothing |
| [loopback.py](../board/loopback.py) | times of light and dark for each code | a carrier, and times 8 times shorter to keep our simulation short |

A partner which takes any answer would show nothing. So we planted a mistake in each of three programs, and then 10 of 10 pings got no answer, and Linux made no USB keyboard and no PS/2 keyboard.

## Verilog and VHDL

Here each bit on a wire comes from code of other people, and only a driver for its registers is ours. Ethernet ran in [run 53336251024](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53336251024) and all others in [run 53336244217](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53336244217).

| Our program | Partner | What happened |
|---|---|---|
| `can`, CAN | [CAN controller](https://github.com/freecores/can) by Igor Mohor | frames go both ways at 125, 250, 500 and 1,000 kbit/s with clocks 0.5% apart, and our chip also finds each rate by itself. If both start on one bit, a lower id wins each time, 9 times our chip and 8 times this controller. 14 spoiled frames come again, each once |
| `jtag_host` and `jtag_fast`, JTAG | [JTAG port](https://github.com/freecores/jtag) by Igor Mohor | our host reads an id, sends bits through a bypass register and writes 20 words which come back right, at 0.5, 3.75 and 12 MHz each |
| `eth`, Ethernet | [10BASE-T port](https://github.com/nipo/nsl) by Nicolas Pouillon, in VHDL, which has run on an FPGA board with a cable | this port hears 1 answer to ARP and 4 to ping in each of 4 cases, with 0, 1, 56 and 212 bytes, clocks 100 ppm apart each way and wires swapped or not. Our link pulses bring its link up. Both share a link which carries one way at a time. In 8 rounds both start to send at about one time, both count 7 crashes, rest a random time and send again, and all 8 frames of each arrive |
| `ps2_device`, PS/2 keyboard | [PS/2 host](https://github.com/freecores/ps2) by John Clayton | this host reads "Our Chip" from our keyboard, and our keyboard takes 12 bytes of this host |
| `usb_kbd` and `usb_fs_kbd`, USB keyboards | [USB host](https://github.com/freecores/usbhostslave) by Steve Fielding | this host finds both keyboards, at low and at full speed, with clocks 0.25% apart, each way |
| `usb_host`, USB | USB device by Steve Fielding, with a small mouse program of ours | our host finds this mouse and reads its moves, with clocks 0.25% apart, each way, also while this mouse refuses two last requests of our host |

Mistakes planted in our programs show here too. This CAN controller takes no frame with another CRC, this USB host gets no answer if our keyboard checks with another polynomial, and a JTAG host which reads one clock late gets a wrong id.

John Clayton's host found a real mistake of ours. This host moves a bit about 4 us after clock rises, while our keyboard read each bit right at this rise, and [a guide by Adam Chapweske](https://www.burtonsys.com/ps2_chapweske.htm) tells a keyboard to read 15 to 25 us later. All our tests had passed, since our own model of a host moves bits only while clock is low. Now our keyboard reads each bit at a next fall, and a test with our first way gets 3 of 3 bytes wrong.

Nicolas Pouillon's port found two more. This port listens before it sends, while our node sent at any time, so frames could crash on a link which carries one way at a time. Once our node listened too, a crash beside this port showed that our node broke off its preamble. A network card [first ends its preamble](https://onlinedocs.microchip.com/oxy/GUID-7A87AF7C-8456-416F-A89B-41F172C54117-en-US-10/GUID-E9344E2C-D705-4F54-9DE6-889540573628.html) and then sends 32 bits of jam, and now our node does so too.

## What this does not show

- No cable, no pad and no noise takes part, and each partner has a perfect clock, only a little off.
- For Ethernet, USB and PS/2 our script draws bits on wires for Linux, so a mistake about bits could still hide there. Only our second table closes this gap.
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

[partners.yaml](../.github/workflows/partners.yaml), [cores.yaml](../.github/workflows/cores.yaml) and [ethernet.yaml](../.github/workflows/ethernet.yaml) hold all other commands and a fixed commit of each partner. We copied no line of these into our repo.
