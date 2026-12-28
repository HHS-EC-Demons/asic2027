# FPGA bench

`board/` builds our unchanged chip with all 14 slots for three FPGA boards. One file per board holds a bitstream, our programs and a script, which loads this chip, runs up to 29 physical checks, saves a raw log and prints one table.

No check has run on hardware yet. Every result on this page comes from a simulation, and line 1 of each raw log says HARDWARE or SIMULATION. Before a simulation starts, [`readback.py`](../board/sim/readback.py) turns each finished bitstream back into a circuit, bit by bit with [prjxray's database](https://github.com/openXC7/prjxray-db), so our checks run on exactly those bits a board gets.

```mermaid
flowchart LR
  pc[laptop or Raspberry Pi, bench.py] <-->|serial line| bridge[bridge, bench.v]
  subgraph FPGA
    bridge <-->|host SPI| chip[our chip, 14 slots]
    bridge -->|levels to play, recorder| wires[any wire on any pin]
    chip <--> wires
  end
  wires <--> parts[flash, Ethernet part, USB cable, jumper wires]
  wires <-->|GPIO| pc
```

| Board | FPGA | Our clock | Highest clock in its timing report | LUTs used | Free wires |
|---|---|---|---|---|---|
| Acorn CLE-215+ | xc7a200t | 60 MHz | 69.0 MHz | 17,910 of 134,600 | 2 and a serial line, all to a Raspberry Pi 5 |
| Arty A7-35T | xc7a35t | 30 MHz | 41.4 MHz | 18,424 of 20,800 | 32, of which 24 go to a Raspberry Pi |
| Basys 3 | xc7a35t | 30 MHz | 41.4 MHz | 18,067 of 20,800 | 32 |

Our chip is made for 60 MHz, but an Arty and a Basys 3 run at half of this clock, so programs with fixed times get halved constants there, and `played` sends each protocol at half speed.

## Run on a public board

[fpgas.online](https://docs.fpgas.online/en/latest/) lends boards for free, with no account and no booking. [Adelaide](https://welland.fpgas.online/fpgas/) lists five Acorn cards. [Chicago](https://ps1.fpgas.online/fpgas/) lists Arty boards, but no camera of a live Arty was found there on December 28, 2026.

| Step | What to do | Minutes |
|---|---|---|
| 1 | Get `bench_acorn` for Adelaide or `bench_arty` for Chicago from a green [board run](https://github.com/HHS-EC-Demons/asic2027/actions/workflows/board.yaml), which needs a GitHub login, and unzip this artifact | 1 |
| 2 | Open a board nobody else uses, press upload and choose `bench_acorn.pyz` or `bench_arty.pyz` | 1 |
| 3 | Type one line from below in its terminal, and read a table at its end | 5 on an Acorn, 3 on an Arty |
| 4 | Copy a raw log to your own computer with one more line, where port and password stand under Accessing directly on a board page | 1 |
| 5 | Press reset, which cuts power and brings a board back as before | 0 |

```
cd Uploads && python3 bench_acorn.pyz
```

```
scp -P PORT pi@welland.fpgas.online:'Uploads/bench_*.log' .
```

Minutes are estimates, since an Acorn alone needs 90 s to take a bitstream.

| Rule of this bench | Source |
|---|---|
| Terminals are shared and public, so never type a password or a token there | [terminal](https://docs.fpgas.online/en/latest/user/shared-terminal.html) |
| Take another board while somebody works on this one | [terminal](https://docs.fpgas.online/en/latest/user/shared-terminal.html) |
| Load memory of an FPGA and never its flash | [Arty](https://docs.fpgas.online/en/latest/user/boards/arty-a7/load.html) |
| Take an Acorn off its PCIe bus before a load, or its host restarts | [Acorn](https://docs.fpgas.online/en/latest/user/boards/acorn/load.html) |
| A reset takes 1.5 to 3 minutes, ends every terminal of this board and deletes all files | [reset](https://docs.fpgas.online/en/latest/user/boards/reset.html) |

Our script follows both load rules by itself, and stops with a reason if a serial line of an Acorn is busy.

## Run on a desk

A Basys 3 or an Arty needs only a USB cable, Python 3 and [openFPGALoader](https://github.com/trabucayre/openFPGALoader).

```
python3 bench_basys3.pyz
```

A check without its wires is skipped, so each wire here is optional.

| Check | Basys 3 | Arty |
|---|---|---|
| `loop` | one jumper from JA1 to JB1 | one jumper from JA1 to JB1 |
| `usb`, green wire of a cut USB cable | JXADC1 | JD1 |
| `usb`, white wire | JXADC2, and 1.5 kΩ from there to JXADC3 | JD2, and 1.5 kΩ from there to JD3 |
| `usb`, black wire | JXADC5 | JD5 |
| `ps2` | a USB keyboard in its socket | none |

Leave red of this USB cable open, since a board has its own power.

To name an unknown device, join its ground to JA5 and up to four wires to JA1, JA2, JA3 and JA4, all at 3.3 V.

```
python3 bench_basys3.pyz --name
```

## Checks

`--list` prints a fixed rule for each check, written before any run, and a failed check stays in its raw log. Results come from [run 52265970352](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52265970352) on circuits read back from all three bitstreams, first from an Acorn at 60 MHz and else from an Arty or a Basys 3 at 30 MHz, where flash, Ethernet part, Raspberry Pi and laptop are models.

| Check | What a pass means | Result on a read back circuit | Result on hardware, empty until a first run |
|---|---|---|---|
| `who` | our bitstream runs, with 14 slots and a commit of its own source | 14 slots | |
| `clock` | our clock generator makes its rate within 1% | 1.0000 s | |
| `memory` | all 1,535 words of our memories keep random bits | 0 words wrong | |
| `wires` | each wire ends where its bench says | 24 pins and 21 GPIO follow, JC1 and JC2 crossed | |
| `loop` | `uart_tx` and `uart_rx` talk over a real wire | 0 bytes wrong, over a wire from JA1 to JB1 | |
| `edges` | edges of `uart_tx` and `spi_ctrl` leave on their exact clocks, by a recorder inside this FPGA | 92 serial and 256 SPI edges, none off | |
| `reply` | `flash_guess` answers a status command in 5 clocks, where `flash_plain` takes 23 | 5 clocks or 83 ns, flash_plain 23 clocks or 383 ns | |
| `serial` | a serial chip with a clock of its own swaps bytes with our chip at 6 rates up to 921,600 baud | 0 bytes wrong | |
| `formats` | 7 and 8 data bits, both parities and 2 stop bits work with this serial chip | 5 formats, 0 bytes wrong | |
| `rate` | `uart_guess` finds an unknown baud rate of a real sender | 8 of 8 rates right | |
| `flash` | `spi_ctrl` reads id and data of a real flash | spansion, id 010219, 64 bytes read | |
| `phy` | `mdio_ctrl` reads both ids of a real Ethernet part | address 1, id 2000 5c90 | |
| `usb` | a laptop takes `usb_kbd` for a keyboard, and turns its light on and off | found, light went on and off | |
| `ps2` | `ps2_host` talks with a real keyboard | not simulated | |
| `i2c` | `i2c_regs` answers an I2C controller of a Raspberry Pi | 0 of 10 wrong at 100 kHz | |
| `eeprom` | `i2c_eeprom` keeps an image which a Raspberry Pi writes in pages | 24 bytes equal, busy 5 times | |
| `spi` | `spi_regs` answers an SPI controller of a Raspberry Pi | 0 of 8 frames wrong | |
| `flash-copy` | `flash_guess` works as a flash of a Raspberry Pi | id 010215, 32 bytes equal by two read commands | |
| `jtag` | OpenOCD, a stock debugger, finds `jtag_tap` | id 0x4ba09477 | |
| `names` | `identify` names unknown senders with wires and rate | uart 8 of 8, spi 4 of 4, i2c 4 of 4 | |
| `nine` | `nine` names real talk of a serial chip, a flash and a Raspberry Pi on wires in random order, and tells each word | serial 2 of 2, flash 2 of 2, Raspberry Pi 1 of 1 | |
| `played` | `nine` names all nine contest protocols, whose levels this FPGA plays on its own pins | 36 of 36 senders of 9 protocols | |
| `listen` | `identify` names and reads talk between a Raspberry Pi and a real flash | flash id 012018, 16 bytes heard right | |
| `digits` | `number` names drawn digits which arrive by serial line | 14 of 14 right | |
| `capture` | a Raspberry Pi decodes bytes of our chip from edges on a wire | 32 bytes decoded, a serial bit takes 104.167 us | |
| `swd` | OpenOCD finds `swd_target` | not simulated | |
| `linux-eeprom` | Linux driver `at24` takes `i2c_eeprom` for a 24c02 and writes 32 bytes | not simulated | |
| `linux-1wire` | Linux driver `w1_therm` reads 21.5 degrees from `ds18b20` | not simulated | |
| `linux-dht` | Linux driver `dht11` reads 21.5 degrees from `dht22_sensor` | not simulated | |

A check without its part is skipped. So `phy` needs an Arty, `ps2` a Basys 3, `usb` one of both, `i2c`, `eeprom`, `capture`, `linux-eeprom` and `linux-1wire` a Raspberry Pi on our wires, and `spi`, `flash-copy`, `jtag`, `listen`, `swd` and `linux-dht` an Arty in Chicago.

A simulation has only models of our own making on its other side, so a first run on a board is also a first test of each point below.

| Point | Checks |
|---|---|
| timing of a placed circuit at its real clock | all |
| pads, wires and cables | `wires`, `loop`, `usb` |
| parts made by somebody else | `flash`, `phy`, `nine`, `listen`, `ps2` |
| clocks which drift against ours | `serial`, `rate`, `names`, `capture` |
| controllers and Linux drivers of a Raspberry Pi, and a stock debugger | `i2c`, `eeprom`, `spi`, `flash-copy`, `jtag`, `swd`, `linux-eeprom`, `linux-1wire`, `linux-dht` |

A raw log of a first run belongs in `docs/bench`, and its values belong in our last column with board and date.
