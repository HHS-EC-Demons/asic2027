# Protocols

Every row runs in simulation against a separate model of its other side, at rates given here. `tools/describe.py` turns about ten lines of text into a controller and a device, so many protocols missing here need no program by hand, see [describe.md](describe.md).

## Names of unknown wires

Each program gets four wires in any order and tells a name, which wire is which, a rate where a protocol has several, then traffic from its first message on.

| Names | Program | Rates | Test |
|---|---|---|---|
| UART either way up, SPI in all four modes, I2C, low speed USB, 10BASE-T Ethernet, JTAG, SWD, PS/2 and CAN | `nine` | 15 UART rates from 1,200 baud to 1 Mbaud, six CAN rates from 83.3 kbit/s to 1 Mbit/s, SPI from 100 kHz to 5 MHz, I2C from 50 to 400 kHz, JTAG and SWD from 250 kHz to 10 MHz, PS/2 from 10.2 to 16.7 kHz | `test_nine`, `test_nine_late`, `test_nine_noise`, `test_nine_text` |
| UART, SPI and I2C | `identify` | eight UART rates from 9,600 to 921,600 baud | `test_identify` |

Other traffic can look like a few good bits, so `nine` gives a name only after

- 8 good bytes in a row for a UART, or 16 at 250,000 baud and faster, where each byte differs from its last one and has a bit that stands alone
- one proof more that a UART is not read upside down, which is 102 us of silence before a first byte at 115,200 baud and faster, a rest of 24 bits at its own level within 204 bytes, or an even byte and five failed readings upside down, where 128 bytes in a row which only make sense as text upside down count as failed too
- 2 frames for SPI from rest, or 3 in mid traffic, where 2 are enough if select stays low for 137 us behind a first byte, and first 7 bits of each frame are neither all 0 nor all 1
- an end of an I2C message once ended messages and answered bytes add up to 3, or 8 answered bytes, where bytes of 00 count for nothing
- 4 good requests in a row for SWD, or one id read after a line reset
- one id read after a tap reset for JTAG, whose maker has a number from 1 to 126, and at most two ones on TMS right behind this id
- 2 good keys for PS/2
- one packet for USB, one frame with a right CRC and a one behind for CAN and one frame start for Ethernet

So a line gets no name while one byte repeats, a UART with a parity bit gets none, and neither does SPI without a select wire, an I2C bus which only calls address 0 to 7, or JTAG without an id read or with an id whose upper half or maker number is 0. A TM1637 display starts, stops and answers like an I2C device, so some of its messages get this name. CAN may have ids of 11 or 29 bits, and of a long id `nine` tells its first 11 bits.

Our host gets a name, then a word with wires, then every word from a first edge on.

| Name | Number | Words after a name |
|---|---|---|
| UART | 1 | each byte |
| SPI | 2 | each byte of one data wire, bit 15 marks a first byte of a frame |
| I2C | 3 | 8 bits and an answer bit below, bit 15 marks a byte after a start |
| USB | 4 | packet name with bit 15, then each byte and its checksum |
| Ethernet | 5 | first 14 bytes of each frame in 7 words, low byte first |
| JTAG | 6 | each id read after a tap reset, low half first |
| SWD | 7 | request with bit 15, then 32 bits of data, low half first |
| PS/2 | 8 | each key |
| CAN | 9 | first 11 bits of an id with bit 15, and bit 14 for a long id, then each data byte |

A host pulls 500,000 words a second at 12 MHz, so SPI above 4 MHz and SWD above 7.6 MHz need rests in between. Ethernet frames may follow each other after 9.6 us, which is a shortest legal rest.

A dense line at 1 Mbaud fills our recorder of 511 changes in 1 ms, so its name comes and its first message can be lost. A name around change 505 can cut a first message in two. Rounds get twice as long in each pass, and a slow rate joins once rounds are long enough for a few bytes, so 1,200, 2,400 and 4,800 baud join in a seventh pass. Our recorder cuts a rest after 2.2 ms, so at these three rates our chip tells no byte from before a name, and begins with a first byte behind a rest of 10 bits. If a sender never rests, our chip gives up on this after 255 tries and looks for 8 good bytes in a row. Up to 8 bytes after a name got lost in our tries where a sender rests, and up to [67 where a sender never does](signals.md#round-five).

## Names of silent devices

A debug port, a flash or a sensor says nothing until somebody talks, so `probe` drives eight wires, one order after another, and `test_probe` hides each device below on wires in random order.

| Finds | How | Rate |
|---|---|---|
| JTAG | sends each pair of wires a reset and reads an id, then sends a mark into each wire left and looks for this mark behind all ids of a chain | 1 MHz |
| SWD | sends each pair a line reset and a request for an id | 1 MHz |
| SPI flash | sends each order of three wires a read of an id | 1 MHz |
| I2C | sends each pair a write of nothing to all 112 addresses | 400 kHz, tested at 1 MHz |

While one thread drives, copies listen on all other wires at once. So 56 orders of TCK and TMS are enough to find a JTAG port among eight wires, where [JTAGulator](https://github.com/grandideastudio/jtagulator/blob/master/JTAGulator.spin) goes through all 336 orders of TCK, TMS and TDO. An SWD port, an SPI flash and an I2C sensor on eight wires get their names within 27.0 ms, in both random orders of `test_probe`.

`probe` first looks for 0.8 ms and leaves alone each wire which somebody else moves. Each id or answer has to come twice or pass a parity check. A wrong order can still drive against an output, so put a resistor of 1 kohm into each wire. `probe` tells an id for each chip of a JTAG chain, but only if a last chip has one. An SWD port which starts dormant and a flash asleep stay unfound.

## Eight protocols at once

`test_together` loads nine programs into one chip, and these fill all 14 threads, all 19 wires, all 8 queues, all 4 wires on chip and 381 of 512 instructions. Each partner is a separate model with times of its own. All talk for 6.8 ms, and our test fails on any wrong byte, any event which starts late and any wire which two sides drive against each other. This test passes [on our source](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52845017967) and [on our finished gates](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52845027630), with equal counts. CAN, USB and Ethernet take no part, since `can`, `usb_kbd` and `eth` hold 306, 253 and 352 instructions, so no two of these fit into one chip at once.

| Program | Role | Rate | Threads | Instructions | In this test |
|---|---|---|---|---|---|
| `uart_tx` | sender | 115,200 baud | 1 | 10 | 72 bytes |
| `uart_rx` | receiver | 115,200 baud, from a sender 2 percent faster | 1 | 10 | 56 bytes |
| `spi_ctrl` | controller | 1 MHz | 1 | 25 | 270 bytes each way |
| `i2c_regs` | target with 16 registers | 400 kHz | 3 | 52 | 187 bytes |
| `ps2_device` | keyboard side | 12.5 kHz | 2 | 60 | 6 bytes, both ways |
| `swd_target` | target | 500 kHz | 1 | 80 | 51 transfers |
| `jtag_tap` | target | 500 kHz | 2 | 100 | 106 scans |
| `ws2812_tx` | sender for 34 LEDs | 800 kHz | 2 | 29 | 136 colours |
| `quadrature` | counts edges of a motor | up to 100,000 edges a second | 1 | 20 | 306 edges |

![Levels of all 19 wires for 0.2 ms, with eight protocols at once](together.svg)

Slots take turns, so a program is slow while all others compute. `test_busy` plays each of these 9 programs with its partner beside 11 to 13 threads which never rest and a host which reads on, and each keeps its rate, [on our source](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52898254042) and [on our finished gates](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52898257121). `python3 tools/pace.py programs/eight.txt` [counts how fast each may talk](assembler.md#how-fast-a-program-may-run) beside any other 13 threads, and no clock above is faster.

`python3 tools/join.py programs/eight.txt` seats each program on wires, queues and data words of its own, and stops if two clash. [assembler.md](assembler.md#several-programs-at-once) says how to write such a plan.

## Two of our chips

Our [Lab](https://asic2027.netlify.app/lab.html#view=programs) joins two of our chips, each with a program of its own. It holds 105 such talks with 157 of our 170 programs, every word arrives as said, and both chips speak in 61 of these. In [one talk](https://asic2027.netlify.app/lab.html#view=programs&pair=Eight+protocols+at+once) both chips speak UART, SPI, I2C, PS/2, SWD, JTAG, DMX512 and PPM with each other at once, on 17 wires for 1.5 ms, from plans `programs/eight_a.txt` and `programs/eight_b.txt`.

`web/test/duo.mjs` plays all talks on our source and compares what both hosts hear. Most models of partners in `test/` are patient, so these talks found faults which our tests had missed, listed in [mistakes.md](mistakes.md).

## Serial

| Protocol | Role | Program | Rate | Test |
|---|---|---|---|---|
| UART, 5 to 9 bits, any parity | send | `uart_any_tx` | 300 baud to 15 Mbaud | `test_uart` |
| UART, 5 to 9 bits, any parity | receive, 3% off | `uart_any_rx` | 300 baud to 6 Mbaud, and 7.5 Mbaud with a start check one clock late | `test_uart` |
| UART at an unknown rate and polarity | receive | `uart_late` | 115,200 and 921,600 baud | `test_tape` |
| RS-485 | half duplex node | `rs485` | 115,200 baud to 6 Mbaud | `test_rs485` |
| Modbus RTU | responder | `modbus` | 19,200 baud 2% off, and 115,200 baud | `test_modbus`, `test_modbus_slow` |
| LIN 2.x | commander | `lin_cmd` | 19,200 baud | `test_lin` |
| LIN 2.x | responder, learns rate | `lin_resp` | 2,400 to 20,100 baud | `test_lin_resp`, `test_lin_slow` |
| DMX512 | both | `dmx_tx`, `dmx_rx` | 250 kbaud, 2% off | `test_dmx` |
| MIDI | both | `midi_tx`, `midi_rx` | 31,250 baud, 1% off | `test_midi` |
| SBUS | both | `sbus_tx`, `sbus_rx` | 100 kbaud, 2% off | `test_sbus` |
| IrDA SIR | both | `irda` | 9,600 and 115,200 baud, 2% off | `test_irda` |
| ISO 7816 T=0 | reader and card | `iso7816` | 31, 93 and 372 clocks a bit | `test_iso7816` |
| DALI | controller and gear | `dali_ctrl`, `dali_gear` | 1,200 baud | `test_dali_ctrl`, `test_dali_gear`, `test_dali_others` |

## Clocked

| Protocol | Role | Program | Rate | Test |
|---|---|---|---|---|
| SPI, modes 0 to 3 | controller | `spi_ctrl` | 1 and 5 MHz | `test_spi` |
| SPI, mode 0 | target | `spi_regs` | 1 and 2.5 MHz | `test_spi` |
| SPI flash, plain | target | `flash_plain` | 2.5 to 4 MHz by command | `test_flash` |
| SPI flash, four guesses | target | `flash_guess` | 5.7 to 18.3 MHz by command | `test_flash` |
| Quad and dual SPI | controller | `quad_ctrl` | 7.5 and 15 MHz | `test_spi_kinds` |
| SPI with 9 bit words | controller | `spi_disp` | 3 and 15 MHz | `test_spi_kinds` |
| SPI over 3 wires | controller | `spi3_ctrl` | 1 and 3.75 MHz | `test_spi_kinds` |
| SPI daisy chain | link | `spi_link` | 1 and 5 MHz | `test_spi_kinds` |
| SD card over SPI | host | `sd_host` | 3.75 and 10 MHz | `test_sdcard` |
| I2C with clock stretching | controller | `i2c_ctrl` | 100 and 400 kHz | `test_i2c` |
| I2C | target | `i2c_regs` | 100 and 400 kHz | `test_i2c` |
| I2C with several controllers, SMBus | controller | `i2c_multi` | 100 kHz to 1 MHz | `test_i2c_bus` |
| I2C memory and port chips | target | `i2c_eeprom`, `i2c_ports` | 100 kHz to 1 MHz | `test_i2c_targets` |
| SWD | host | `swd_host` | 1 and 3.5 MHz | `test_swd` |
| SWD | target | `swd_target` | 1 and 4 MHz | `test_swd` |
| SWD, a debug port with a memory behind it | target | `swd_mem` | 0.2 to 4 MHz | `test_swd` |
| JTAG | host | `jtag_host` | 0.5 and 3.75 MHz | `test_jtag` |
| JTAG | target | `jtag_tap` | 1 and 1.75 MHz | `test_jtag` |
| MDIO clause 22 and 45 | both | `mdio_ctrl`, `mdio_phy` | 1 and 2.5 MHz | `test_mdio` |
| I2S and TDM | both | `audio_ctrl`, `audio_tgt` | 44.1 to 96 kHz | `test_audio` |
| Microwire | both | `microwire_ctrl`, `microwire_mem` | 0.5 to 2 MHz | `test_microwire` |
| PS/2 | both | `ps2_host`, `ps2_device` | 10 to 16.7 kHz | `test_ps2` |
| NES and SNES pads | both | `pad_host`, `pad_dev` | console timing | `test_pads` |
| PlayStation pads | both | `psx_host`, `psx_pad` | 250 and 500 kHz | `test_pads` |
| 74HC595 and 74HC165 | controller | `shift_io` | 1 and 10 MHz | `test_pads` |
| HX711 scale amplifier | controller | `hx711` | 500 kHz | `test_hx711` |
| TM1637 | controller | `tm1637` | 500 kHz | `test_displays` |
| HD44780 | controller | `lcd` | 4 wire bus | `test_displays` |

## Pulses

| Protocol | Role | Program | Rate | Test |
|---|---|---|---|---|
| 1-Wire | controller | `onewire_ctrl` | standard and overdrive | `test_onewire`, `test_onewire_search` |
| DS18B20 | target | `ds18b20` | shortest and longest slots | `test_ds18b20`, `test_ds18b20_search` |
| WS2812 and SK6812 | send, receive and pass on | `ws2812_tx`, `ws2812_rx`, `ws2812_pixel` | 800 kbit/s | `test_ws2812` |
| DHT22 | both | `dht22_read`, `dht22_sensor` | sensor timing | `test_dht` |
| Joybus, N64 and GameCube | both | `joybus_ctrl`, `joybus_pad` | bit unit 6% off | `test_joybus` |
| HDMI CEC | both | `cec_ctrl`, `cec_target` | CEC timing | `test_cec`, `test_cec_refusals` |
| SENT | both | `sent_tx`, `sent_rx` | 3 and 10 us ticks, 20% off | `test_sent` |
| NEC infrared | both | `nec_tx`, `nec_rx` | 38 kHz carrier | `test_nec`, `test_nec_tx` |
| RC5 and RC6 infrared | both | `rc5_tx`, `rc5_rx`, `rc6_tx`, `rc6_rx` | 36 kHz carrier | `test_rc5`, `test_rc6` |
| Sony SIRC infrared | both | `sirc_tx`, `sirc_rx` | 40 kHz carrier | `test_sirc` |
| Infrared receiver part, and four remotes at once | receive | `ir_part` | 36 to 40 kHz carrier | `test_remotes` |
| Wiegand 26 | both | `wiegand_tx`, `wiegand_rx` | reader timing | `test_wiegand` |
| Servo, 8 wires | send | `servo` | 3 and 20 ms frames | `test_servo` |
| PPM, 8 channels | both | `ppm_tx`, `ppm_rx` | 20 ms frames | `test_servo` |
| Quadrature | receive | `quadrature` | every edge | `test_motion` |
| Step and direction | send | `stepper` | with ramps | `test_motion` |
| Frequency and duty | receive | `meter` | one wire | `test_meter` |
| DShot to a motor driver | sender | `dshot_tx` | 150 to 1,200 kbit/s | `test_dshot` |
| DShot on one of four wires, finds wire and rate | receiver | `dshot_rx` | 150, 300, 600 and 1,200 kbit/s, 1% off | `test_dshot` |
| DShot with an answer on one wire | flight controller | `dshot_bidir` | 300 and 600 kbit/s, answers 6% off | `test_dshot` |

## Line codes

Chip does bit stuffing, checksums, line coding and clock recovery itself.

| Protocol | Role | Program | Rate | Test |
|---|---|---|---|---|
| CAN 2.0 A and B | node with arbitration, retries and error flags | `can` | 125 kbit/s to 1 Mbit/s, 1% off | `test_can`, `test_can_send`, `test_can_arbitration` |
| CAN at an unknown rate | node | `can` | 50 kbit/s to 1 Mbit/s | `test_can_rate`, `test_can_rate_noise` |
| USB low speed | keyboard | `usb_kbd` | 1.5 Mbit/s, 1.5% off | `test_usb` |
| USB low speed | host | `usb_host` | 1.5 Mbit/s, 1.5% off | `test_usb_host` |
| USB full speed | keyboard | `usb_fs_kbd` | 12 Mbit/s, 0.25% off | `test_usb_fs` |
| USB full speed | listener | `usb_sniff` | 12 Mbit/s, 0.25% off | `test_usb_sniff` |
| 10BASE-T Ethernet, answers ARP and ping, sends again after a crash | node on a shared link, or both ways at once | `eth` | 10 Mbit/s, 100 ppm off with 7 ns of jitter, 8% off without | `test_eth` |
| HDLC, NRZ and NRZI | both | `hdlc` | 64 kbit/s to 1 Mbit/s | `test_hdlc` |
| Manchester, plain and differential, finds rate | both | `manch` | 50 kbit/s to 1 Mbit/s 10% off, sends to 5 Mbit/s | `test_manch` |
| S/PDIF | both | `spdif` | 48 kHz, 0.2% off | `test_spdif` |
| MIL-STD-1553B | terminal and controller | `mil1553` | 1 Mbit/s, 0.1% off | `test_mil1553` |
| ARINC 429 | both | `arinc429` | 12.5 and 100 kbit/s, 1% off | `test_arinc429` |

## Written after our source was frozen

Nobody picked these 33 protocols. Sigrok's library holds 131 decoders at commit [71f4514](https://github.com/sigrokproject/libsigrokdecode/tree/71f451443029322d57376214c330b518efd84f88), and 68 of these read wires themselves. Our rule took each one which names a wire protocol, unless a program of ours for this protocol was in our repository at commit [b997d14](https://github.com/HHS-EC-Demons/asic2027/commit/b997d14), which froze our source.

| 68 decoders which read wires | Number | Names |
|---|---|---|
| in our list | 33 | `ac97`, `aud`, `avr_pdi`, `caliper`, `cjtag`, `dcf77`, `dsi`, `em4100`, `em4305`, `flexray`, `ieee488`, `lfast`, `lpc`, `maple_bus`, `mcs48`, `miller`, `morse`, `ook`, `parallel`, `pjdl`, `qi`, `rc_encode`, `sae_j1850_vpw`, `sda2506`, `sdcard_sd`, `sdq`, `sle44xx`, `swim`, `t55xx`, `tlc5620`, `usb_power_delivery`, `xy2-100`, `z80` |
| had a program at b997d14 | 28 | `am230x`, `can`, `cec`, `dali`, `graycode`, `i2c`, `i2s`, `ir_irmp`, `ir_nec`, `ir_rc5`, `ir_rc6`, `ir_sirc`, `jtag`, `mdio`, `microwire`, `onewire_link`, `ps2`, `pwm`, `rgb_led_ws281x`, `spdif`, `spi`, `st7735`, `stepper_motor`, `swd`, `tdm_audio`, `uart`, `usb_signalling`, `wiegand` |
| name no protocol | 6 | `counter`, `guess_bitrate`, `jitter`, `numbers_and_state`, `signature`, `timing` |
| left out by us | 1 | `seven_segment` reads a display whose wires hold still levels, and `led_digits` came later with [sigrok's catalogue](catalogue.md) |

We wrote this rule and this list down before we froze our source, but published neither. [GitHub's record](https://github.com/HHS-EC-Demons/asic2027/activity) has our frozen source on December 27, 2026, 04:09:56 UTC, our first program 22 minutes later and our last one 2 hours and 14 minutes later.

| First version | Protocols |
|---|---|
| right as written | 13 |
| repaired after a first test, or after sigrok's decoder disagreed | 16 |
| right as written, while our own test was wrong | 4 |

No repair touched our chip. [unseen.csv](unseen.csv) has a first run of each on GitHub, and all 133 tests of these 33 protocols pass on our finished gates in [run 52546938012](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52546938012).

| Protocol | Role | Program | Rate | Test |
|---|---|---|---|---|
| DSI lighting | both | `dsi_ctrl`, `dsi_gear` | 1200 baud, 10% off | `test_dsi` |
| Miller code of ISO 14443 A, modified and plain | both | `miller_tx`, `miller_rx` | 106 kbit/s, 2% off | `test_miller` |
| PT2262 and EV1527 radio remotes | both | `remote_tx`, `remote_rx` | 350 us units, tested 10 times faster, 30% off | `test_rc_encode` |
| Morse | both | `morse_tx`, `morse_rx` | 60 ms dots, tested 2400 times faster | `test_morse` |
| Qi, messages of a device | both | `qi_device`, `qi_charger` | 2 kbit/s, 4% off | `test_qi` |
| SDQ, id wire of phones | both | `sdq_host`, `sdq_device` | measured times | `test_sdq` |
| DCF77 time signal | both | `dcf77_tx`, `dcf77_rx` | 1 bit/s, tested 5000 times faster | `test_dcf77` |
| EM4100 tag | both | `em4100_tag`, `em4100_read` | 125 kHz field, 64, 32 and 16 cycles a bit | `test_em4100` |
| T5577 tag | both | `t55xx_tag`, `t55xx_ctrl` | 125 kHz field, 64, 16 and 8 cycles a bit | `test_t55xx` |
| EM4305 tag | both | `em4305_tag`, `em4305_ctrl` | 125 kHz field, 64 and 16 cycles a bit | `test_em4305`, `test_em4305_tag` |
| Oregon Scientific v3 weather sensors | both | `ook_tx`, `ook_rx` | 1024 bit/s, tested 10 times faster, 3% off | `test_ook` |
| Digital caliper | both | `caliper_tx`, `caliper_rx` | 4 to 8.3 kbit/s | `test_caliper` |
| SAE J1850 VPW | node with arbitration and retries | `j1850` | 10.4 and 41.6 kbit/s | `test_j1850` |
| PJDL, single wire link of PJON | sender and receiver with answers | `pjdl_tx`, `pjdl_rx` | 2.0 to 3.3 kB/s, modes 1 to 4 | `test_pjdl`, `test_pjdl_rx` |
| Commodore serial bus, IEEE 488 on three wires | controller and drive | `iec` | sends 7.7 kbit/s, hears up to 25 kbit/s | `test_iec`, `test_iec_drive` |
| Sega Maple bus | console and device | `maple` | sends 2 Mbit/s, hears 1.3 to 2.7 Mbit/s | `test_maple` |
| AC'97 | controller | `ac97` | 12.288 MHz, 48 kHz stereo both ways | `test_ac97` |
| LFAST, slow mode | both | `lfast` | 5 Mbit/s, 0.05% off | `test_lfast` |
| USB Power Delivery | port of a source or a sink with answers and retries | `usb_pd` | 300 kbit/s, hears 270 to 330 kbit/s | `test_usb_pd` |
| FlexRay | node with one static slot | `flexray` | 10 Mbit/s, 0.15% off | `test_flexray` |
| Z80 bus | i/o port with interrupts | `z80` | 2.5 and 4 MHz | `test_z80` |
| LPC | host with a slow clock | `lpc` | 0.8 to 2.9 MHz, a PC board has 33 MHz | `test_lpc` |
| TLC5620 converter | both | `tlc5620_ctrl`, `tlc5620_dac` | 0.5 and 1 MHz | `test_tlc5620` |
| XY2-100 laser scanner | both | `xy2_100_tx`, `xy2_100_head` | 1 and 2 MHz, 1% off | `test_xy2_100` |
| SDA 2506 memory | both | `sda2506_ctrl`, `sda2506_mem` | 100 kHz | `test_sda2506` |
| Parallel bus with 8 data wires | both | `parallel_tx`, `parallel_rx` | 15 MHz in blocks of 16 bytes, 256 bytes at most | `test_parallel` |
| SLE 4442 card | reader and card | `sle44xx_read`, `sle44xx_card` | 7 and 50 kHz | `test_sle44xx` |
| AUD, SuperH branch trace | port and probe | `aud_trace`, `aud_probe` | 10 and 20 MHz | `test_aud` |
| SWIM, STM8 debug wire | both | `swim_host`, `swim_port` | both speeds 5% off, wake 5 times faster except once | `test_swim` |
| PDI, XMEGA debug port | both | `pdi_host`, `pdi_target` | 12 kHz to 5 MHz | `test_avr_pdi` |
| MCS-48 program memory bus | cpu side and memory of 1 Kbyte | `mcs48_cpu`, `mcs48_mem` | 2.5 us for each byte, as at 6 MHz | `test_mcs48` |
| cJTAG, OScan1 | host and front of a tap | `cjtag_host`, `cjtag_tap` | 0.5 to 3 MHz | `test_cjtag` |
| SD card, 1 and 4 data wires | host | `sdmode_host` | 0.4, 5 and 10 MHz, a card allows [25 MHz](https://docs.amd.com/r/en-US/am011-versal-acap-trm/Speed-Modes) at its default speed | `test_sdmode` |

## Written for sigrok's catalogue

In these rows our chip plays both ends, and a decoder of sigrok reads their wires, see [catalogue.md](catalogue.md). A host gives five general parts their answers, so one program plays many chips.

| Protocol | Role | Program | Rate | Test |
|---|---|---|---|---|
| SPI, modes 0 to 3 | any part | `spi_device` | 1 MHz | `test_catalogue` |
| SPI over 3 wires | any part | `spi3_device` | 0.5 MHz | `test_catalogue` |
| I2C | any part | `i2c_device` | 100 and 400 kHz | `test_catalogue` |
| 1-Wire | any part | `onewire_device` | standard | `test_catalogue` |
| JTAG | any registers | `jtag_device` | 0.5 MHz | `test_catalogue` |
| SPI with a wire for data or command | both | `spi_dc`, `display` | 3.75 MHz | `test_catalogue` |
| Rotary encoder | send | `encoder` | an edge each 10 us | `test_catalogue` |
| 7 segment display with 4 digits | send | `led_digits` | 250 pictures a second | `test_catalogue` |
