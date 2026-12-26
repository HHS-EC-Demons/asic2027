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
