# Sigrok's catalogue

[Sigrok](https://sigrok.org) is a free logic analyzer, and people read unknown wires with its decoders. Its library holds 131 of these at commit [71f4514](https://github.com/sigrokproject/libsigrokdecode/tree/71f451443029322d57376214c330b518efd84f88). Eight only measure or filter wires, and our chip plays all other 123, without any change in `src`.

| Count | |
|---|---|
| decoders which read pins of our chip | 123 of 123 |
| cases which agree | 136 of 136, [run 52618907139](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52618907139) |
| words we compare | 4,859 |
| programs written for this list | 9 |
| left out, since these are no protocols | `counter`, `guess_bitrate`, `i2cdemux`, `i2cfilter`, `jitter`, `numbers_and_state`, `signature`, `timing` |

In each case our source runs in Icarus Verilog with its programs loaded, a sampler takes levels of our pins, and sigrok's own command line reads these samples. We wrote down before what a decoder has to say, from a data sheet of a part or from a protocol's text. A case agrees if each word comes in this order, none is missing, none is added, and our own test of this traffic passes too.

A decoder which ignores our pins would agree with anything. So each case is read again at least 5 times, each time with one pulse missing on one of its wires, and agrees only once sigrok's words differ. Two decoders of radio tags, `em4305` and `t55xx`, look only at pauses, so nothing changed there until 8 pulses in a row were missing, while one pulse was enough in all other 134 cases.

A library as distributions ship it is too old for some decoders, so [referee.yaml](../.github/workflows/referee.yaml) builds sigrok from source. `python3 referee.py <case>` in `test` shows all a decoder said.

## One table for many parts

48 of these cases come from one test, [test_catalogue.py](../test/test_catalogue.py), in which our chip plays a controller and a part at once on joined wires. A new part needs no new program there, only lines like these in [catalogue.py](../test/catalogue.py), with bytes on its wires and what these mean.

```
("80 d8", "Frequency: 433MHz", "Capacitance: 12.5pF"),
("82 d9", "Power management"),
("c6 47", "4.8kbps"),
```

Five programs play any part whose answers come from a host, [spi_device.s](../programs/spi_device.s), [spi3_device.s](../programs/spi3_device.s), [i2c_device.s](../programs/i2c_device.s), [onewire_device.s](../programs/onewire_device.s) and [jtag_device.s](../programs/jtag_device.s).

## What this does not show

- No real part was connected. For real ones look at [board.md](board.md) and at recordings of strangers in [signals.md](signals.md).
- In all 48 cases of this one test both ends are ours, so a mistake we made at both ends would show only through sigrok.
- A case plays typical traffic of a part and not all of its commands.
- Ten cases run faster than their protocol, `dcf77` 5,000 times, and sigrok gets a matching sample rate.
- Four decoders say no words of their own here, but hand bits to a next one.

## Faults of decoders

We found these while our own traffic looked right, and our cases go around each one.

| Decoder | Fault |
|---|---|
| `rfm12` | stops at a frequency and at a sync pattern, since it reads a third byte of two and a name nobody set, and prints 0 dB as 0B |
| `jtag_ejtag` | tells what a control scan held only when a next scan ends, so our host reads this register twice each time |
| `amulet_ascii` | stops at each read command, since a name in it was never set |
| `lm75` | takes each byte for register 0, and reads temperatures below zero as large ones |
| `mxc6225xu` | stops at registers 4 and above |
| `mlx90614` | wants a second start with a write bit, where this part gets a read bit |

## All decoders

| Decoder | Reads | Test | Cases | Words |
|---|---|---|---|---|
| `ac97` | Audio Codec '97 | [ac97](../test/test_ac97.py) | 1 | 41 |
| `ad5626` | Analog Devices AD5626 | [catalogue](../test/test_catalogue.py) | 1 | 3 |
| `ad79x0` | Analog Devices AD79x0 | [catalogue](../test/test_catalogue.py) | 1 | 13 |
| `ade77xx` | Analog Devices ADE77xx | [catalogue](../test/test_catalogue.py) | 1 | 5 |
| `adf435x` | Analog Devices ADF4350/1 | [catalogue](../test/test_catalogue.py) | 1 | 17 |
| `adns5020` | Avago ADNS-5020 | [catalogue](../test/test_catalogue.py) | 1 | 9 |
| `adxl345` | Analog Devices ADXL345 | [catalogue](../test/test_catalogue.py) | 1 | 22 |
| `am230x` | Aosong AM230x/DHTxx/RHTxx | [dht](../test/test_dht.py) | 1 | 16 |
| `amulet_ascii` | Amulet LCD ASCII | [catalogue](../test/test_catalogue.py) | 1 | 22 |
| `arm_etmv3` | ARM Embedded Trace Macroblock v3 | [catalogue](../test/test_catalogue.py) | 1 | 20 |
| `arm_itm` | ARM Instrumentation Trace Macroblock | [catalogue](../test/test_catalogue.py) | 1 | 15 |
| `arm_tpiu` | ARM Trace Port Interface Unit | [catalogue](../test/test_catalogue.py) | 1 | 26 |
| `atsha204a` | Microchip ATSHA204A | [catalogue](../test/test_catalogue.py) | 1 | 19 |
| `aud` | Advanced User Debugger | [aud](../test/test_aud.py) | 1 | 40 |
| `avr_isp` | AVR In-System Programming | [catalogue](../test/test_catalogue.py) | 1 | 12 |
| `avr_pdi` | Atmel Program and Debug Interface | [avr_pdi](../test/test_avr_pdi.py) | 1 | 21 |
| `caliper` | Digital calipers | [caliper](../test/test_caliper.py) | 1 | 5 |
| `can` | Controller Area Network | [can_send](../test/test_can_send.py) | 1 | 67 |
| `cc1101` | Texas Instruments CC1101 | [catalogue](../test/test_catalogue.py) | 1 | 18 |
| `cec` | HDMI-CEC | [cec](../test/test_cec.py) | 1 | 4 |
| `cfp` | 100 Gigabit C form-factor pluggable | [catalogue](../test/test_catalogue.py) | 1 | 11 |
| `cjtag` | Compact Joint Test Action Group (IEEE 1149.7) | [cjtag](../test/test_cjtag.py) | 2 | 50 |
| `dali` | Digital Addressable Lighting Interface | [dali_ctrl](../test/test_dali_ctrl.py) | 1 | 4 |
| `dcf77` | DCF77 time protocol | [dcf77](../test/test_dcf77.py) | 1 | 15 |
| `dmx512` | Digital MultipleX 512 | [dmx](../test/test_dmx.py) | 1 | 62 |
| `ds1307` | Dallas DS1307 | [catalogue](../test/test_catalogue.py) | 1 | 2 |
| `ds2408` | Maxim DS2408 | [catalogue](../test/test_catalogue.py) | 1 | 26 |
| `ds243x` | Maxim DS2432/3 | [catalogue](../test/test_catalogue.py) | 1 | 25 |
| `ds28ea00` | Maxim DS28EA00 1-Wire digital thermometer | [catalogue](../test/test_catalogue.py) | 1 | 17 |
| `dsi` | Digital Serial Interface | [dsi](../test/test_dsi.py) | 1 | 4 |
| `edid` | Extended Display Identification Data | [catalogue](../test/test_catalogue.py) | 1 | 22 |
| `eeprom24xx` | 24xx I²C EEPROM | [i2c_targets](../test/test_i2c_targets.py) | 1 | 6 |
| `eeprom93xx` | 93xx Microwire EEPROM | [microwire](../test/test_microwire.py) | 1 | 36 |
| `em4100` | RFID EM4100 | [em4100](../test/test_em4100.py), [em4305_tag](../test/test_em4305_tag.py), [t55xx](../test/test_t55xx.py) | 3 | 3 |
| `em4305` | RFID EM4205/EM4305 | [em4305](../test/test_em4305.py) | 1 | 14 |
| `enc28j60` | Microchip ENC28J60 | [catalogue](../test/test_catalogue.py) | 1 | 25 |
| `flexray` | FlexRay | [flexray](../test/test_flexray.py) | 1 | 90 |
| `graycode` | Gray code and rotary encoder | [catalogue](../test/test_catalogue.py) | 1 | 99 |
| `hdcp` | HDCP over HDMI | [catalogue](../test/test_catalogue.py) | 1 | 7 |
| `i2c` | Inter-Integrated Circuit | [i2c](../test/test_i2c.py) | 1 | 29 |
| `i2s` | Integrated Interchip Sound | [audio](../test/test_audio.py) | 1 | 64 |
| `ieee488` | IEEE-488 GPIB/HPIB/IEC | [iec](../test/test_iec.py), [iec_drive](../test/test_iec_drive.py) | 2 | 51 |
| `ir_irmp` | IR IRMP | [nec_tx](../test/test_nec_tx.py) | 1 | 1 |
| `ir_nec` | IR NEC | [nec_tx](../test/test_nec_tx.py) | 1 | 4 |
| `ir_rc5` | IR RC-5 | [rc5](../test/test_rc5.py) | 1 | 8 |
| `ir_rc6` | IR RC-6 | [rc6](../test/test_rc6.py) | 1 | 4 |
| `ir_sirc` | Sony IR (SIRC) | [sirc](../test/test_sirc.py) | 1 | 4 |
| `jtag` | Joint Test Action Group (IEEE 1149.1) | [cjtag](../test/test_cjtag.py), [jtag](../test/test_jtag.py) | 2 | 48 |
| `jtag_ejtag` | Joint Test Action Group / EJTAG (MIPS) | [catalogue](../test/test_catalogue.py) | 1 | 35 |
| `jtag_stm32` | Joint Test Action Group / ST STM32 | [catalogue](../test/test_catalogue.py) | 1 | 22 |
| `lfast` | NXP LFAST interface | [lfast](../test/test_lfast.py) | 1 | 199 |
| `lin` | Local Interconnect Network | [lin](../test/test_lin.py) | 1 | 5 |
| `lm75` | National LM75 | [catalogue](../test/test_catalogue.py) | 1 | 6 |
| `lpc` | Low Pin Count | [lpc](../test/test_lpc.py) | 1 | 12 |
| `ltc242x` | Linear Technology LTC242x | [catalogue](../test/test_catalogue.py) | 1 | 2 |
| `ltc26x7` | Linear Technology LTC26x7 | [catalogue](../test/test_catalogue.py) | 1 | 13 |
| `maple_bus` | SEGA Maple bus | [maple](../test/test_maple.py) | 2 | 372 |
| `max72xx` | Maxim MAX7219/MAX7221 | [catalogue](../test/test_catalogue.py) | 1 | 7 |
| `mcp230xx` | Microchip MCP230XX | [catalogue](../test/test_catalogue.py) | 1 | 6 |
| `mcs48` | Intel MCS-48 | [mcs48](../test/test_mcs48.py) | 2 | 176 |
| `mdio` | Management Data Input/Output | [mdio](../test/test_mdio.py) | 1 | 8 |
| `microwire` | Microwire | below microwire | 1 | |
| `midi` | Musical Instrument Digital Interface | [midi](../test/test_midi.py) | 1 | 4 |
| `miller` | Miller encoding | [miller](../test/test_miller.py) | 2 | 12 |
| `mlx90614` | Melexis MLX90614 | [catalogue](../test/test_catalogue.py) | 1 | 4 |
| `modbus` | Modbus RTU over RS232/RS485 | [modbus](../test/test_modbus.py) | 1 | 41 |
| `morse` | Morse code | [morse](../test/test_morse.py) | 1 | 11 |
| `mrf24j40` | Microchip MRF24J40 | [catalogue](../test/test_catalogue.py) | 1 | 5 |
| `mxc6225xu` | MEMSIC MXC6225XU | [catalogue](../test/test_catalogue.py) | 1 | 4 |
| `nes_gamepad` | Nintendo Entertainment System gamepad | [pads](../test/test_pads.py) | 1 | 4 |
