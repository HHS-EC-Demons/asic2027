# Protocols

Every row runs in simulation against a separate model of its other side, at rates given here.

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
| SPI flash, six guesses | target | `flash_guess` | 5.7 to 18.3 MHz by command | `test_flash` |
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
| JTAG | host | `jtag_host` | 0.5 and 3.75 MHz | `test_jtag` |
| JTAG | target | `jtag_tap` | 1 and 1.25 MHz | `test_jtag` |
| MDIO clause 22 and 45 | both | `mdio_ctrl`, `mdio_phy` | 1 and 2.5 MHz | `test_mdio` |
| I2S and TDM | both | `audio_ctrl`, `audio_tgt` | 44.1 to 96 kHz | `test_audio` |
| Microwire | both | `microwire_ctrl`, `microwire_mem` | 0.5 to 2 MHz | `test_microwire` |
| PS/2 | both | `ps2_host`, `ps2_device` | 10 to 16.7 kHz | `test_ps2` |
| NES and SNES pads | both | `pad_host`, `pad_dev` | console timing | `test_pads` |
| PlayStation pads | both | `psx_host`, `psx_pad` | 250 and 500 kHz | `test_pads` |
| 74HC595 and 74HC165 | controller | `shift_io` | 1 and 10 MHz | `test_pads` |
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
| Wiegand 26 | both | `wiegand_tx`, `wiegand_rx` | reader timing | `test_wiegand` |
| Servo, 8 wires | send | `servo` | 3 and 20 ms frames | `test_servo` |
| PPM, 8 channels | both | `ppm_tx`, `ppm_rx` | 20 ms frames | `test_servo` |
| Quadrature | receive | `quadrature` | every edge | `test_motion` |
| Step and direction | send | `stepper` | with ramps | `test_motion` |
| Frequency and duty | receive | `meter` | one wire | `test_meter` |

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
| 10BASE-T Ethernet, answers ARP and ping | both at once | `eth` | 10 Mbit/s, 100 ppm off | `test_eth` |
| HDLC, NRZ and NRZI | both | `hdlc` | 64 kbit/s to 1 Mbit/s | `test_hdlc` |
| Manchester, plain and differential, finds rate | both | `manch` | 50 kbit/s to 1 Mbit/s 10% off, sends to 5 Mbit/s | `test_manch` |
| S/PDIF | both | `spdif` | 48 kHz, 0.2% off | `test_spdif` |
| MIL-STD-1553B | terminal and controller | `mil1553` | 1 Mbit/s, 0.1% off | `test_mil1553` |
| ARINC 429 | both | `arinc429` | 12.5 and 100 kbit/s, 1% off | `test_arinc429` |

## Written after our source was frozen

| Protocol | Role | Program | Rate | Test |
|---|---|---|---|---|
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
| SD card, 1 and 4 data wires | host | `sdmode_host` | 0.4, 5 and 10 MHz | `test_sdmode` |
