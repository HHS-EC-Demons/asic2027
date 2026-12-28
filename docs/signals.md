# Signals of real devices

Other people recorded these signals from real devices with logic analyzers, and we played each recording in simulation into pads of our Verilog, so no board took part. Our chip gets levels on uio0 to uio3 only, without a protocol, a wire order or a rate, and [programs/nine.s](../programs/nine.s) has to name one of nine protocols, each wire and a rate before a recording counts as right.

## Nine protocols

| traffic | devices | recordings | round one, 9415d6e | round two, f22b015 | hold enough | of these right in round one | of these right in round two |
|---|---|---|---|---|---|---|---|
| uart | 12 | 80 | 74, 0, 6 | 72, 0, 8 | 76 | 74 | 72 |
| uart at five rates added later | 5 | 28 | 0, 0, 28 | 8, 0, 20 | 18 | 0 | 8 |
| spi | 19 | 34 | 11, 2, 21 | 12, 3, 19 | 20 | 11 | 12 |
| i2c | 29 | 136 | 87, 0, 49 | 93, 0, 43 | 131 | 87 | 93 |
| usb | 3 | 11 | 11, 0, 0 | 11, 0, 0 | 11 | 11 | 11 |
| jtag | 2 | 12 | 3, 0, 9 | 1, 4, 7 | 5 | 3 | 1 |
| swd | 1 | 3 | 3, 0, 0 | 3, 0, 0 | 3 | 3 | 3 |
| ps2 | 1 | 2 | 2, 0, 0 | 2, 0, 0 | 2 | 2 | 2 |
| can | 2 | 14 | 4, 0, 10 | 6, 0, 8 | 6 | 4 | 6 |
| all | 74 | 320 | 195, 2, 123 | 208, 7, 105 | 272 | 195 | 208 |

Each round counts right, wrong and no name. Round one played nine.s of commit 9415d6e, which was finished before nine.s had played any recording. Round two played commit f22b015, which we changed after we knew why names were missing in round one, so only round one is free of tuning. Nobody changes a finished round later.

28 uarts run at a rate which no version could name in round one, and these count here as well. Last columns leave out recordings which hold less than [protocols.md](protocols.md#names-of-unknown-wires) lists for a name, such as one frame, one byte or a call which no device answers. A script of ours counts this with sigrok decoders, so this second count uses a rule of our own.

No recording of 10 Mbit ethernet exists in this collection, so this name has made traffic only. [SigNet-10](https://data.mendeley.com/datasets/vcbmwf7s4w/1) and [a smaller set](https://data.mendeley.com/datasets/x8x39r6nmt/1) hold 20,337 real frames from an oscilloscope in 3.55 GB, but a bot check on this site stops programs, so a person has to fetch these files first.

| traffic | right names | middle time to a name | every word right | words sent | before our tape | missing later | wrong words | extra |
|---|---|---|---|---|---|---|---|---|
| uart | 72 | 1.71 ms | 69 | 14,663 | 185 | 144 | 0 | 1 |
| uart at five rates added later | 8 | 116 ms | 1 | 757 | 109 | 0 | 0 | 0 |
| spi | 12 | 2.54 ms | 7 | 19,869 | 2,098 | 4,521 | 161 | 54 |
| i2c | 93 | 5.32 ms | 75 | 201,177 | 8,472 | 3,410 | 0 | 0 |
| usb | 11 | 9.09 ms | 10 | 3,243 | 1,234 | 0 | 0 | 0 |
| jtag | 1 | 1.49e+03 ms | 1 | 2 | 0 | 0 | 0 | 0 |
| swd | 3 | 0.327 ms | 2 | 4,506 | 0 | 104 | 0 | 0 |
| ps2 | 2 | 195 ms | 2 | 34 | 0 | 0 | 0 | 0 |
| can | 6 | 1.39 ms | 6 | 1,690 | 0 | 0 | 0 | 0 |
| all | 208 | 2.5 ms | 173 | 245,941 | 12,098 | 8,179 | 161 | 55 |

Our older [programs/identify.s](../programs/identify.s) names only uart, spi and i2c and has no check against other traffic. Of 250 recordings of these three 179 got a right name and 37 a wrong one, and 89 of 232 other recordings got a wrong name as well, so nine.s took over.

## Other traffic

Each of these speaks another protocol, or breaks a rule which every name of ours needs, so no name is a good end and a wrong name is a bad one. Cells count right, wrong and no name here too.

| traffic | recordings | round one, 9415d6e | round two, f22b015 |
|---|---|---|---|
| other protocols | 147 | 0, 1, 146 | 0, 2, 145 |
| spi without a low select | 2 | 0, 0, 2 | 0, 0, 2 |
| uart at another rate or word length | 7 | 4, 0, 3 | 4, 0, 3 |
| usb full speed | 6 | 0, 0, 6 | 0, 0, 6 |

## Recordings below our sample rate

These were sampled too slowly for our rule, so no row above counts these, but we played each one as well.

| traffic | devices | recordings | round one, 9415d6e | round two, f22b015 |
|---|---|---|---|---|
| spi | 5 | 13 | 6, 2, 5 | 8, 0, 5 |
| i2c | 3 | 5 | 1, 2, 2 | 0, 1, 4 |
| usb | 1 | 4 | 3, 0, 1 | 3, 0, 1 |
| jtag | 3 | 6 | 0, 0, 6 | 0, 1, 5 |
| swd | 2 | 24 | 1, 1, 22 | 7, 1, 16 |
| can | 1 | 1 | 0, 0, 1 | 1, 0, 0 |
| spi without a low select | 1 | 1 | 0, 0, 1 | 0, 0, 1 |
| uart at another rate or word length | 3 | 4 | 0, 0, 4 | 0, 0, 4 |
| usb full speed | 1 | 1 | 0, 0, 1 | 0, 0, 1 |
| all | 20 | 59 | 11, 5, 43 | 19, 3, 37 |

## Why a right name is missing

| cause | round one, 9415d6e | round two, f22b015 | traffic | what would give a name |
|---|---|---|---|---|
| a protocol outside our list | 146 | 145 | 145 other protocols | nothing, since no name is right |
| a rate outside our list | 28 | 0 |  | a longer list of rates |
| a word of 7 or 9 bits | 3 | 3 | 3 uart at another rate or word length | a round for each word length |
| a can fd frame | 8 | 8 | 8 can | a reader for this format |
| a first can frame with an id of 29 bits | 2 | 0 |  | a reader for long ids |
| no select wire goes low | 5 | 5 | 3 spi, 2 spi without a low select | a round without a select wire |
| select rises with a last clock edge | 2 | 0 |  | a look at a clock after select rose |
| a rate of 12 Mbit/s | 6 | 6 | 6 usb full speed | a program for full speed only |
| a false name came first | 3 | 9 | 4 jtag, 3 spi, 2 other protocols | stricter checks in a round |
| too few frames or messages | 36 | 16 | 8 i2c, 8 spi | a lower need, but then false names come first more often |
| too few bytes with a lone bit | 4 | 14 | 10 uart at five rates added later, 4 uart | a lower need, but then false names come first more often |
| no id read after a reset | 7 | 6 | 6 jtag | a name without an id, but then other clocked traffic passes |
| first 7 bits all equal | 1 | 3 | 3 spi | a look at more bits of a frame |
| no device answers | 1 | 0 |  | a name without an answer, but then other clocked traffic passes |
| an address below 8 | 3 | 3 | 3 i2c | a name for a reserved address |
| good ones over 511 changes apart | 19 | 2 | 2 spi | a lower need, or a longer tape on a chip |
| over 511 changes before a right round | 8 | 35 | 28 i2c, 3 spi, 3 uart, 1 jtag | a longer tape on a chip, or more rounds side by side |
| enough words but no name | 0 | 15 | 10 uart at five rates added later, 4 i2c, 1 uart | a look at each one |
| sampled too slowly for our rule | 59 | 59 |  | nothing, a poor recording |
| sigrok finds nothing or complains | 8 | 8 |  | nothing, a poor recording |
| no sample rate | 6 | 6 |  | nothing, a poor recording |
| made by software | 35 | 35 |  | nothing, no real device |
| no edge | 1 | 1 |  | nothing, an empty recording |
| more than four wires | 10 | 10 |  | nothing, our tape hears four wires |

| ids of a can recording | recordings | round one, 9415d6e | round two, f22b015 |
|---|---|---|---|
| 11 bits | 1 | 1, 0, 0 | 1, 0, 0 |
| 29 bits | 1 | 0, 0, 1 | 1, 0, 0 |
| 11 and 29 bits | 4 | 3, 0, 1 | 4, 0, 0 |
| can fd | 8 | 0, 0, 8 | 0, 0, 8 |

## Wrong names

| recording | protocol | round one | round two | cause |
|---|---|---|---|---|
| spi/adf4351/set-4000mhz | spi | can data1 500000 after 0.897 ms | no name | a steady clock, 10.8 us low and 3.2 us high, reads as a can frame of zeros whose checksum is 0 too |
| spi/mx25l1605d/mx25l1605d_write | spi | i2c sda1 scl3 after 26.4 ms | right | sampled too slowly for our rule, so data seems to move at odd times |
| swd/stlink_openocd/wait_retry | swd | i2c sda3 scl2 after 4.81 ms | right | sampled too slowly for our rule, so data seems to move at odd times |
| sdcard/spi_mode/xmore_512mb/xmore_512mb_read_3blocks_A | spi | uart data2 1000000 turned after 39 ms | no name | a clock of 1 MHz gives bits of 1 us, and blocks read from a memory card hold 16 good bytes in a row for such a uart |
| i2c/eeprom_24xx/onsemi_cat24c256/glasgow-firmware-flash | i2c | uart data1 1000000 turned after 3 ms | uart data1 1000000 turned after 11.5 ms | sampled too slowly for our rule, so data seems to move at odd times |
| spi/spiflash/winbond_w25q80d/chip_erase_and_writes | spi | uart data1 921600 turned after 6.96 ms | right | sampled too slowly for our rule, so data seems to move at odd times |
| avr_pdi/atxmega128a1/atxmega128a1-pdi-flash-write-blinky | avr_pdi | uart data0 1000000 turned after 74.9 ms | no name | pdi sends frames of a uart beside a clock of 1 MHz, and these fit an inverted one too |
| i2c/eeprom_24xx/onsemi_cat24c256/glasgow-firmware-flash_snippet | i2c | uart data3 1000000 turned after 4.12 ms | no name | sampled too slowly for our rule, so data seems to move at odd times |
| spi/adxl345/adxl345_registers | spi | right | spi clk3 data0 cs1 after 7.23 ms | a data wire is low through two whole frames and high between these, so this wire reads as a select |
| spi/rfm12/rfm12 | spi | right | spi clk0 data3 cs2 after 629 ms | a data wire is low through two whole frames and high between these, so this wire reads as a select |
| swd/stlinkv2_win_utility/stm32f429zit6_erase_bank2 | swd | no name | i2c sda2 scl0 after 1,034 ms | sampled too slowly for our rule, so data seems to move at odd times |
| dsi/rako_wda-600/rako_wda-600_dsi | dsi | no name | uart data0 1200 turned after 414 ms | half a bit of dsi is 0.83 ms long, so these fit bits of a uart at 1200 baud |
| jtag/olimex_stm32-h103/olimex_stm32-h103_cmd_stm32f1x_options_read_0_10s | jtag | no name | jtag tck1 tms0 tdo3 tdi2 after 1,321 ms | tdo rests high between scans, so tdo reads as tms, and a word which a debugger writes reads as an id |
| display/st7735/st7735_unknown_command_snippet | st7735 | no name | spi clk0 data1 cs3 after 1,714 ms | these three wires do carry spi, but a fourth wire tells commands from data, so our rule counts any name as wrong |
| jtag/olimex_stm32-h103/olimex_stm32-h103_flash_fancyblink | jtag | right | jtag tck0 tms1 tdo3 tdi2 after 305 ms | tdo rests high between scans, so tdo reads as tms, and a word which a debugger writes reads as an id |
| spi/cc1101/cc1101-read-write | spi | right | spi clk3 data1 cs2 after 0.424 ms | a data wire is low through two whole frames and high between these, so this wire reads as a select |
| jtag/olimex_stm32-h103/olimex_stm32-h103_init_10s | jtag | right | jtag tck1 tms2 tdo3 tdi0 after 217 ms | tdo rests high between scans, so tdo reads as tms, and a word which a debugger writes reads as an id |
| jtag/glyn_tonga2/glyn_tonga2_reset | jtag | no name | spi clk2 data0 cs3 after 131 ms | sampled too slowly for our rule, so data seems to move at odd times |
| jtag/olimex_stm32-h103/olimex_stm32-h103_init_reset_init_10s | jtag | right | jtag tck0 tms1 tdo3 tdi2 after 312 ms | tdo rests high between scans, so tdo reads as tms, and a word which a debugger writes reads as an id |

## Programs for a known protocol

Here a program for one protocol gets wires and a rate, and a recording is complete once our chip outputs every message a sigrok decoder reads from this recording.

| protocol | devices | recordings | complete at first | complete now | messages by sigrok | missing | wrong | extra |
|---|---|---|---|---|---|---|---|---|
| [uart](../programs/uart_any_rx.s) | 30 | 195 | 194 | 194 | 159,259 | 5,277 | 2,260 | 2,151 |
| [i2c](../signals/i2c_tap.s) | 30 | 141 | 129 | 141 | 288,930 | 0 | 0 | 0 |
| [spi](../signals/spi_tap.s) | 21 | 36 | 28 | 36 | 685,206 | 0 | 0 | 0 |
| [swd](../signals/swd_tap.s) | 3 | 28 | 27 | 28 | 119,686 | 0 | 0 | 0 |
| [am230x sensor](../signals/dht_tap.s) | 9 | 24 | 24 | 24 | 295 | 0 | 0 | 25 |
| [jtag](../signals/jtag_tap.s) | 4 | 18 | 15 | 15 | 4,912 | 699 | 47 | 0 |
| [em4100 tag](../signals/tag_tap.s) | 4 | 16 | 0 | 16 | 192 | 0 | 0 | 16 |
| [caliper](../programs/caliper_rx.s) | 1 | 14 | 14 | 14 | 194 | 0 | 0 | 0 |
| [spi](../signals/spi_fast_tap.s) | 6 | 14 | 5 | 11 | 186,750 | 7,293 | 761 | 255 |
| [usb low speed](../signals/usb_tap.s) | 3 | 14 | 13 | 13 | 5,121 | 192 | 79 | 927 |
| [1-wire](../signals/onewire_tap.s) | 5 | 12 | 11 | 12 | 31,208 | 0 | 0 | 58 |
| [nec remote](../programs/nec_rx.s) | 3 | 10 | 10 | 10 | 138 | 0 | 0 | 0 |
| [usb power delivery](../signals/pd_tap.s) | 4 | 9 | 8 | 9 | 479 | 0 | 0 | 0 |
| [can](../programs/can.s) | 2 | 8 | 6 | 6 | 4,288 | 1,428 | 14 | 0 |
| [ws2812 leds](../programs/ws2812_rx.s) | 3 | 8 | 7 | 7 | 965,597 | 0 | 4 | 0 |
| [mdio](../signals/mdio_tap.s) | 3 | 6 | 6 | 6 | 384 | 0 | 0 | 0 |
| [hdmi cec](../signals/cec_tap.s) | 1 | 5 | 5 | 5 | 450 | 0 | 0 | 0 |
| [oregon weather sensor](../signals/ook_tap.s) | 5 | 5 | 5 | 5 | 5 | 0 | 0 | 0 |
| [hp signature](../signals/signature_tap.s) | 1 | 5 | 4 | 4 | 28 | 0 | 1 | 0 |
| [flexray](../signals/flexray_tap.s) | 1 | 4 | 4 | 4 | 39 | 0 | 0 | 0 |
| [rc5 remote](../programs/rc5_rx.s) | 1 | 4 | 0 | 4 | 55 | 0 | 0 | 0 |
| [dcf77](../signals/dcf77_tap.s) | 1 | 3 | 1 | 3 | 16 | 0 | 0 | 1 |
| [rc6 remote](../signals/rc6_tap.s) | 2 | 3 | 2 | 3 | 74 | 0 | 0 | 0 |
| [pt2262 remote](../signals/remote_tap.s) | 1 | 3 | 2 | 3 | 36 | 0 | 0 | 0 |
| [sirc remote](../programs/sirc_rx.s) | 1 | 2 | 2 | 2 | 6 | 0 | 0 | 0 |
| [pjdl](../programs/pjdl_rx.s) | 1 | 2 | 0 | 2 | 45 | 0 | 0 | 0 |
| [ps/2](../programs/ps2_host.s) | 1 | 2 | 2 | 2 | 34 | 0 | 0 | 0 |
| [qi](../programs/qi_charger.s) | 2 | 2 | 2 | 2 | 136 | 0 | 0 | 0 |
| [xy2-100](../signals/xy2_tap.s) | 1 | 2 | 0 | 2 | 29 | 0 | 0 | 1 |
| [dali](../signals/dali_tap.s) | 1 | 1 | 1 | 1 | 18 | 0 | 0 | 0 |
| [dsi](../programs/dsi_gear.s) | 1 | 1 | 1 | 1 | 39 | 0 | 0 | 0 |
| [i2s](../signals/i2s_tap.s) | 1 | 1 | 1 | 1 | 16,932 | 0 | 0 | 0 |
| [j1850 vpw](../programs/j1850.s) | 1 | 1 | 0 | 0 | 14 | 0 | 1 | 139 |
| [step motor](../signals/step_tap.s) | 1 | 1 | 1 | 1 | 738 | 0 | 0 | 0 |
| [wiegand](../signals/wiegand_tap.s) | 1 | 1 | 0 | 1 | 2 | 0 | 0 | 0 |
| all | 156 | 601 | 530 | 588 | 2,471,335 | 14,889 | 3,167 | 3,573 |

Our programs output every message in 588 of 601 recordings of 156 devices, and 14,889 of 2,471,335 messages are missing and 3,167 are wrong. Another 58 recordings were not complete at first, because of faults in our own listeners, which we repaired after this first result. Left out are 41 made by software, 17 of can fd and faster usb, which no program of ours speaks, 14 in which sigrok finds nothing, 6 without a sample rate.

| why words are missing or wrong | fault of | recordings |
|---|---|---|
| sampled too slowly for our rule | recording | 3 jtag, 2 can, 1 spi, 1 uart, 1 usb low speed |
| 4 of 249,624 bits differ, each a last one before a rest, and sigrok reads a 1 there although this pulse lasts 500 ns while every other 1 lasts 750 ns | sigrok | 1 ws2812 leds |
| a first message after 110 ms of silence is missing, and we have not found why | program | 1 j1850 vpw |
| one of 17 signatures differs, and 8 of 100 data changes come in same sample as a clock edge | recording | 1 hp signature |
| a clock of 25 MHz, while our chip reads spi up to 20 MHz | chip | 1 spi |
| a clock of 50 MHz, while our chip reads spi up to 20 MHz | chip | 1 spi |

After a first result we also changed what counts for four protocols, since a sigrok decoder guesses after a gap or a false pulse. A dcf77 minute needs right parities and a time which exists, a j1850 message needs a right crc, a pjdl frame needs at least one byte, and a digit which sigrok writes as U in a pt2262 message matches any digit of ours.

Chameleon [publishes](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/a20d1d2931cbd54cdab3b4ef4365dbd291ae78cf/docs/recordings.md) such a count for programs of a chip in simulation, and a table below holds only recordings both teams played. Chameleon plays 250 ms of a uart and shortens silences, and answers as a device on i2c and spi, while we play 2 to 6 s of each recording unchanged and only listen. Two exceptions are dcf77, which both teams play 1,000 times faster, and remotes, where we add 10 ms of silence since some recordings start inside a first pulse.

| name used by Chameleon | recordings of both | complete at first by ours | complete now by ours | complete by theirs |
|---|---|---|---|---|
| cec | 5 | 5 | 5 | 5 |
| usb power delivery | 9 | 8 | 9 | 7 |
| qi | 2 | 2 | 2 | 2 |
| can | 8 | 6 | 6 | 6 |
| sae j1850 vpw | 1 | 0 | 0 | 0 |
| dmx512 | 17 | 17 | 17 | 15 |
| dali | 1 | 1 | 1 | 1 |
| dsi | 1 | 1 | 1 | 1 |
| em4100 | 16 | 0 | 16 | 16 |
| wiegand | 1 | 0 | 1 | 1 |
| dcf77 | 3 | 1 | 3 | 0 |
| ir nec | 10 | 10 | 10 | 10 |
| ir rc5 | 4 | 0 | 4 | 4 |
| ir rc6 | 3 | 2 | 3 | 3 |
| ir sirc | 2 | 2 | 2 | 1 |
| am230x | 22 | 22 | 22 | 22 |
| ook oregon | 4 | 4 | 4 | 4 |
| uart | 147 | 147 | 147 | 143 |
| usb ls | 9 | 9 | 9 | 5 |
| pjdl | 2 | 0 | 2 | 2 |
| caliper | 14 | 14 | 14 | 14 |
| signature | 4 | 4 | 4 | 4 |
| rc encode | 3 | 2 | 3 | 2 |
| stepper motor | 1 | 1 | 1 | 1 |
| xy2 100 | 2 | 0 | 2 | 2 |
| flexray | 4 | 4 | 4 | 3 |
| i2c target | 102 | 95 | 102 | 92 |
| mdio | 3 | 3 | 3 | 3 |
| spi target | 2 | 2 | 2 | 2 |
| i2s | 1 | 1 | 1 | 1 |
| all | 403 | 363 | 400 | 372 |

## Made traffic

A script of ours draws waves of 40 ms from seeds 9000 to 9047 with random rates, modes, gaps and wire orders. We chose between versions of nine.s on seeds 9200 to 9605, but older versions had played some cases from seed 9000 on too, so this table is no blind test. Our chip starts at rest or up to 5.9 ms into traffic, while wires nobody uses stand still or carry noise, but SPI and JTAG leave no wire free.

| traffic | cases | right | no name | wrong | middle time from rest | middle time in mid traffic | longest time | every later word right | of these from a first word on |
|---|---|---|---|---|---|---|---|---|---|
| uart | 96 | 83 | 13 | 0 | 3.84 ms | 5.89 ms | 29 ms | 83 | 36 |
| spi | 96 | 91 | 5 | 0 | 1.57 ms | 0.984 ms | 33.9 ms | 74 | 14 |
| i2c | 96 | 93 | 3 | 0 | 2.06 ms | 3.96 ms | 45.6 ms | 92 | 33 |
| usb | 96 | 96 | 0 | 0 | 1.17 ms | 0.872 ms | 3.01 ms | 96 | 48 |
| ethernet | 96 | 96 | 0 | 0 | 0.603 ms | 0.532 ms | 21.6 ms | 95 | 32 |
| jtag | 96 | 96 | 0 | 0 | 0.654 ms | 0.249 ms | 5.35 ms | 96 | 48 |
| swd | 96 | 94 | 1 | 1 | 0.673 ms | 0.657 ms | 17.5 ms | 93 | 40 |
| ps2 | 96 | 96 | 0 | 0 | 6.46 ms | 10.7 ms | 23.1 ms | 96 | 47 |
| can | 96 | 95 | 0 | 1 | 2.18 ms | 2.8 ms | 12.2 ms | 95 | 47 |
| all | 864 | 840 | 22 | 2 | 1.44 ms | 1.45 ms | 45.6 ms | 820 | 345 |

| starts from | free wires | cases | right | no name | wrong |
|---|---|---|---|---|---|
| rest | still | 168 | 167 | 1 | 0 |
| rest | noise | 168 | 159 | 8 | 1 |
| rest | none | 96 | 94 | 2 | 0 |
| mid traffic | still | 168 | 166 | 1 | 1 |
| mid traffic | noise | 168 | 161 | 7 | 0 |
| mid traffic | none | 96 | 93 | 3 | 0 |

820 of 840 right names came with every later word as sent, 19 with a word nobody sent there and 1 without some last words. All 16 cases of spi at 5 MHz with frames of up to 129 bytes are among these, because such a frame holds 625,000 bytes a second while a host reads at most 312,500 words a second from our chip, and all come out whole on our C copy once a host reads three times as fast. In four others one spi frame came 5 bits short, one ethernet frame had 7 wrong words, a swd bus at 10 MHz lost 5 requests right after a name and an i2c name came after a last message.

Wrong names are spi for a swd bus beside two wires of noise and a rate of 100 kbit/s for a can bus at 125 kbit/s. Of 22 cases without a name 17 get one on our C copy once waves last 200 ms, and 5 others are uarts with random pauses of up to 30 bits between bytes, so 8 bytes in a row without a pause of 10 bits are rare there.

We write nine.s with a faster copy of our chip in C, and all 864 cases ran on both, of which 9 gave another answer or time on our Verilog.

## Which recordings

We wrote this rule before a first run.

1. Recordings come from [sigrok-dumps](https://github.com/sigrokproject/sigrok-dumps) at commit 0ad1347, whose README puts all files in public domain unless noted otherwise.
2. Protocol, wires and rate come from test lists of [sigrok-test](https://github.com/sigrokproject/sigrok-test) at commit fc52cda, so other people say what is true. A recording without an entry takes one from a neighbour in same folder if wire names of both are alike, and wire names of a recording are enough for i2c, jtag and swd, which need no rate.
3. Recordings without a sample rate or without samples are left out, and so are recordings made by software.
4. A sample rate is high enough with four samples a bit for uart, can and usb, and elsewhere if nine of ten clock pulses last two samples or more.
5. A sigrok decoder reads at least one whole word in a recording and complains at most once in ten words.
6. Play starts 2 ms before a first change and ends 2 s after this change, or where a recording ends.
7. A seed puts wires on uio0 to uio3 in a random order, and free pads stay high.
8. Recordings of other protocols on one to four wires are played as well, and no name is right for these.
9. Programs for a known protocol play all recordings with an entry for this protocol, and recordings of Chameleon's list too, with wires and rates of [this list](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/a20d1d2931cbd54cdab3b4ef4365dbd291ae78cf/test/recordings/run.py).

After our first results with [programs/identify.s](../programs/identify.s) we added one more step for all later runs, and wires now rest for 0.1 s after a recording ends, because some recordings end before a round of a program does.

## What counts

| answer | meaning |
|---|---|
| right | protocol, all wires, rate and polarity are true |
| wrong | one of these is false, or a protocol outside our list got a name |
| no name | no name came before a recording ended |

A name is followed by all traffic since our tape began, and `diff` compares these words with words from a sigrok decoder, which reads same samples. A try without a name starts a new tape, so words sent before a last try count apart. Missing words were on a wire but not in our output, wrong words have another value, and extra words were never on a wire.

## Limits

What each name needs is a list in [protocols.md](protocols.md#names-of-unknown-wires), and these limits come on top.

| limit | comes from |
|---|---|
| at most 511 changes fit between two looks at a wire, so a longer burst ends a try | chip |
| an edge sits on a grid of 16.7 ns, so ethernet fits up to about 7 ns of jitter | chip |
| usb and ethernet need both lines or a receiver, since pads hear levels of 3.3 V only | pads |
| a first frame which no round can read comes back in each pass while our tape holds this frame, so a slow bus can stay without a name | program |

## How to repeat a table

```
git clone https://github.com/sigrokproject/sigrok-dumps dumps
git clone https://github.com/sigrokproject/sigrok-test
signals/build.sh
python3 signals/replay.py dumps sigrok-test --reader nine --rest 0.1 --out nine.csv
python3 signals/causes.py nine.csv dumps sigrok-test --out causes.csv
python3 signals/replay.py dumps sigrok-test --reader nine --rest 0.1 --damage lost --after 0.5 --out lost.csv
curl -sSfLO https://raw.githubusercontent.com/vignesh-nagarajan-vn/Chameleon-ASIC/a20d1d2931cbd54cdab3b4ef4365dbd291ae78cf/test/recordings/results.json
python3 signals/known.py dumps sigrok-test --theirs results.json --out known.csv
python3 signals/made.py --long 1 --out made.csv
```

Each table comes from one of these files, which name every recording, wire order, answer and count of words.

| file | holds | run |
|---|---|---|
| [nine_first.csv](signals/nine_first.csv) | first round of nine.s, of which no answer changes later | [52253277600](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52253277600) |
| [nine_second.csv](signals/nine_second.csv) | second round of nine.s, which nobody changes later either | [52339958731](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52339958731) |
| [identify.csv](signals/identify.csv) | identify.s, which names uart, spi and i2c | [52249460446](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52249460446) |
| [known_first.csv](signals/known_first.csv) | first result of programs for a known protocol, with a run for each row | |
| [known.csv](signals/known.csv) | programs for a known protocol now, with a run for each row | |
| [made_copy.csv](signals/made_copy.csv) | same cases on our C copy | |
