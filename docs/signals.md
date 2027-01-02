# Signals of real devices

Other people recorded these signals from real devices with logic analyzers, and we played each recording in simulation into pads of our Verilog, so no board took part. Our chip gets levels on uio0 to uio3 only, without a protocol, a wire order or a rate, and [programs/nine.s](../programs/nine.s) has to name one of nine protocols, each wire and a rate before a recording counts as right.

| We played | cases | right | no name | wrong |
|---|---|---|---|---|
| [devices drawn by a public lottery](#larger-blind-test) after our program was final, made by a script of ours | 8,640 | 8,475 | 164 | 1 |
| devices drawn by [a second public lottery](#second-public-lottery) after we repaired this program, played once | 10,560 | 10,282 | 278 | 0 |
| devices drawn by [a third public lottery](#third-public-lottery) after our program and our chip had changed again, played once | 11,520 | 11,272 | 246 | 2 |
| [an earlier blind test](#made-traffic) with waves by this script | 864 | 850 | 14 | 0 |
| [recordings of real devices](#nine-protocols), before any tuning | 320 | 195 | 123 | 2 |
| these recordings again, after we tuned our program on all 320 | 320 | 212 | 108 | 0 |
| [recordings of other protocols](#other-traffic), where no name is right | 147 | | 145 | 2 |
| [recordings of 81 strangers](#fresh-recordings), played once after our program was final | 308 | 169 | 131 | 8 |
| [other traffic of 52 strangers](#fresh-recordings), where no name is right | 240 | | 236 | 4 |

We tuned commit a9a14c1 on these sets with older counts, and now 234 recordings of real devices, 207 of strangers and 8,541 cases of our first lottery get a right name, so [round four](#round-four) puts both versions side by side with each loss. Its successor 23d8ea45 repairs [two reads of unset words](#round-five), and one of these two could give reads of an i2c sensor a wrong name. Our final commit 58235dbc then loses fewer words after a name, and [round five](#round-five) counts all sets again with it.

## Nine protocols

| traffic | devices | recordings | round one, 9415d6e | round two, f22b015 | round three, adecd80 | hold enough | of these right in round one | of these right in round two | of these right in round three |
|---|---|---|---|---|---|---|---|---|---|
| uart | 12 | 80 | 74, 0, 6 | 72, 0, 8 | 72, 0, 8 | 76 | 74 | 72 | 72 |
| uart at five rates added later | 5 | 28 | 0, 0, 28 | 8, 0, 20 | 8, 0, 20 | 18 | 0 | 8 | 8 |
| spi | 19 | 34 | 11, 2, 21 | 12, 3, 19 | 15, 0, 19 | 20 | 11 | 12 | 15 |
| i2c | 29 | 136 | 87, 0, 49 | 93, 0, 43 | 93, 0, 43 | 131 | 87 | 93 | 93 |
| usb | 3 | 11 | 11, 0, 0 | 11, 0, 0 | 11, 0, 0 | 11 | 11 | 11 | 11 |
| jtag | 2 | 12 | 3, 0, 9 | 1, 4, 7 | 2, 0, 10 | 5 | 3 | 1 | 2 |
| swd | 1 | 3 | 3, 0, 0 | 3, 0, 0 | 3, 0, 0 | 3 | 3 | 3 | 3 |
| ps2 | 1 | 2 | 2, 0, 0 | 2, 0, 0 | 2, 0, 0 | 2 | 2 | 2 | 2 |
| can | 2 | 14 | 4, 0, 10 | 6, 0, 8 | 6, 0, 8 | 6 | 4 | 6 | 6 |
| all | 74 | 320 | 195, 2, 123 | 208, 7, 105 | 212, 0, 108 | 272 | 195 | 208 | 212 |

Each round counts right, wrong and no name. Round one played nine.s of commit 9415d6e, which was finished before nine.s had played any recording. Round two played commit f22b015, which we changed after we knew why names were missing in round one, so only round one is free of tuning. Round three played commit adecd80 and is tuned on these recordings, because 7 wrong names of round two led to this change. Of these 4 were jtag ids with maker number 0 or with three ones on tms right behind, and 3 were spi frames with a data wire as select, so nine.s now counts no such id and looks at select in one more frame. Rounds two and three are therefore no blind tests, and [a table of made traffic](#made-traffic) is one. Nobody changes a finished round later.

28 uarts run at a rate which no version could name in round one, and these count here as well. Last columns leave out recordings which hold too little for a name by our needs in rounds one and two, such as one frame, one byte or a call which no device answers. A script of ours counts this with sigrok decoders, so this second count uses a rule of our own. [protocols.md](protocols.md#names-of-unknown-wires) lists what a name needs now, which is more than before for spi and jtag.

No recording of 10 Mbit ethernet exists in this collection, so this name has made traffic only. [SigNet-10](https://data.mendeley.com/datasets/vcbmwf7s4w/1) and [a smaller set](https://data.mendeley.com/datasets/x8x39r6nmt/1) hold 20,337 real frames from an oscilloscope in 3.55 GB, but a bot check on this site stops programs, so a person has to fetch these files first.

| traffic | right names | middle time to a name | every word right | words sent | before our tape | missing later | wrong words | extra |
|---|---|---|---|---|---|---|---|---|
| uart | 72 | 1.72 ms | 69 | 14,663 | 329 | 0 | 0 | 1 |
| uart at five rates added later | 8 | 116 ms | 1 | 757 | 109 | 0 | 0 | 0 |
| spi | 15 | 7.13 ms | 9 | 20,074 | 1,990 | 4,553 | 161 | 54 |
| i2c | 93 | 5.32 ms | 75 | 201,177 | 11,963 | 0 | 0 | 0 |
| usb | 11 | 9.1 ms | 10 | 3,243 | 1,234 | 0 | 0 | 0 |
| jtag | 2 | 1,087 ms | 1 | 8 | 4 | 0 | 0 | 0 |
| swd | 3 | 0.327 ms | 2 | 4,506 | 0 | 104 | 0 | 0 |
| ps2 | 2 | 195 ms | 2 | 34 | 0 | 0 | 0 | 0 |
| can | 6 | 1.4 ms | 6 | 1,690 | 0 | 0 | 0 | 0 |
| all | 212 | 2.6 ms | 175 | 246,152 | 15,629 | 4,657 | 161 | 55 |

4,553 of these missing words, 161 wrong and 54 extra ones come from one spi recording with a clock of 16.7 MHz, while nine.s reads spi up to 5 MHz. Another 104 are swd words which sigrok reads in a recording of wait and fault answers, and 102 of these are all ones. One extra byte comes from a uart whose last byte our 2 s cut in two.

Our older [programs/identify.s](../programs/identify.s) names only uart, spi and i2c and has no check against other traffic. Of 250 recordings of these three 179 got a right name and 37 a wrong one, and 89 of 232 other recordings got a wrong name as well, so nine.s took over.

## Other traffic

Each of these speaks another protocol, or breaks a rule which every name of ours needs, so no name is a good end and a wrong name is a bad one. Cells count right, wrong and no name here too.

| traffic | recordings | round one, 9415d6e | round two, f22b015 | round three, adecd80 |
|---|---|---|---|---|
| other protocols | 147 | 0, 1, 146 | 0, 2, 145 | 0, 2, 145 |
| spi without a low select | 2 | 0, 0, 2 | 0, 0, 2 | 0, 0, 2 |
| uart at another rate or word length | 7 | 4, 0, 3 | 4, 0, 3 | 4, 0, 3 |
| usb full speed | 6 | 0, 0, 6 | 0, 0, 6 | 0, 0, 6 |

## Recordings below our sample rate

These were sampled too slowly for our rule, so no row above counts these, but we played each one as well.

| traffic | devices | recordings | round one, 9415d6e | round two, f22b015 | round three, adecd80 |
|---|---|---|---|---|---|
| spi | 5 | 13 | 6, 2, 5 | 8, 0, 5 | 6, 0, 7 |
| i2c | 3 | 5 | 1, 2, 2 | 0, 1, 4 | 0, 2, 3 |
| usb | 1 | 4 | 3, 0, 1 | 3, 0, 1 | 3, 0, 1 |
| jtag | 3 | 6 | 0, 0, 6 | 0, 1, 5 | 0, 0, 6 |
| swd | 2 | 24 | 1, 1, 22 | 7, 1, 16 | 8, 1, 15 |
| can | 1 | 1 | 0, 0, 1 | 1, 0, 0 | 1, 0, 0 |
| spi without a low select | 1 | 1 | 0, 0, 1 | 0, 0, 1 | 0, 0, 1 |
| uart at another rate or word length | 3 | 4 | 0, 0, 4 | 0, 0, 4 | 0, 0, 4 |
| usb full speed | 1 | 1 | 0, 0, 1 | 0, 0, 1 | 0, 0, 1 |
| all | 20 | 59 | 11, 5, 43 | 19, 3, 37 | 18, 3, 38 |

## Why a right name is missing

| cause | round one, 9415d6e | round two, f22b015 | round three, adecd80 | traffic | what would give a name |
|---|---|---|---|---|---|
| a protocol outside our list | 146 | 145 | 145 | 145 other protocols | nothing, since no name is right |
| a rate outside our list | 28 | 0 | 0 |  | a longer list of rates |
| a word of 7 or 9 bits | 3 | 3 | 3 | 3 uart at another rate or word length | a round for each word length |
| a can fd frame | 8 | 8 | 8 | 8 can | a reader for this format |
| a first can frame with an id of 29 bits | 2 | 0 | 0 |  | a reader for long ids |
| no select wire goes low | 5 | 5 | 5 | 3 spi, 2 spi without a low select | a round without a select wire |
| select rises with a last clock edge | 2 | 0 | 0 |  | a look at a clock after select rose |
| a rate of 12 Mbit/s | 6 | 6 | 6 | 6 usb full speed | a program for full speed only |
| a false name came first | 3 | 9 | 2 | 2 other protocols | stricter checks in a round |
| too few frames or messages | 36 | 16 | 16 | 8 i2c, 8 spi | a lower need, but then false names come first more often |
| too few bytes with a lone bit | 4 | 14 | 16 | 11 uart at five rates added later, 5 uart | a lower need, but then false names come first more often |
| no id read after a reset | 7 | 6 | 7 | 7 jtag | a name without an id, but then other clocked traffic passes |
| first 7 bits all equal | 1 | 3 | 3 | 3 spi | a look at more bits of a frame |
| no device answers | 1 | 0 | 0 |  | a name without an answer, but then other clocked traffic passes |
| an address below 8 | 3 | 3 | 3 | 3 i2c | a name for a reserved address |
| a repeated start hides a next message | 0 | 0 | 4 | 4 i2c | a reader which goes on from a repeated start |
| good ones over 511 changes apart | 19 | 2 | 2 | 2 spi | a lower need, or a longer tape on a chip |
| good ones further apart than a round lasts | 0 | 0 | 5 | 4 uart at five rates added later, 1 i2c | longer rounds |
| over 511 changes before a right round | 8 | 35 | 36 | 27 i2c, 3 spi, 3 uart, 3 jtag | a longer tape on a chip, or more rounds side by side |
| rounds for a rate this slow come too seldom | 0 | 0 | 5 | 5 uart at five rates added later | more rounds side by side |
| enough words but no name | 0 | 15 | 0 |  | a look at each one |
| sampled too slowly for our rule | 59 | 59 | 59 |  | nothing, a poor recording |
| sigrok finds nothing or complains | 8 | 8 | 8 |  | nothing, a poor recording |
| no sample rate | 6 | 6 | 6 |  | nothing, a poor recording |
| made by software | 35 | 35 | 35 |  | nothing, no real device |
| no edge | 1 | 1 | 1 |  | nothing, an empty recording |
| more than four wires | 10 | 10 | 10 |  | nothing, our tape hears four wires |

Our script knows three more causes since round two, so 15 recordings of round two with enough words but no name stand under other causes in round three, 5 under rounds for a rate this slow come too seldom, 4 under good ones further apart than a round lasts, 4 under a repeated start hides a next message, 2 under too few bytes with a lone bit.

| ids of a can recording | recordings | round one, 9415d6e | round two, f22b015 | round three, adecd80 |
|---|---|---|---|---|
| 11 bits | 1 | 1, 0, 0 | 1, 0, 0 | 1, 0, 0 |
| 29 bits | 1 | 0, 0, 1 | 1, 0, 0 | 1, 0, 0 |
| 11 and 29 bits | 4 | 3, 0, 1 | 4, 0, 0 | 4, 0, 0 |
| can fd | 8 | 0, 0, 8 | 0, 0, 8 | 0, 0, 8 |

## Wrong names

| recording | protocol | round one | round two | round three | cause |
|---|---|---|---|---|---|
| spi/adf4351/set-4000mhz | spi | can data1 500000 after 0.897 ms | no name | no name | a steady clock, 10.8 us low and 3.2 us high, reads as a can frame of zeros whose checksum is 0 too |
| spi/mx25l1605d/mx25l1605d_write | spi | i2c sda1 scl3 after 26.4 ms | right | right | sampled too slowly for our rule, so data seems to move at odd times |
| swd/stlink_openocd/wait_retry | swd | i2c sda3 scl2 after 4.81 ms | right | right | sampled too slowly for our rule, so data seems to move at odd times |
| sdcard/spi_mode/xmore_512mb/xmore_512mb_read_3blocks_A | spi | uart data2 1000000 turned after 39 ms | no name | no name | a clock of 1 MHz gives bits of 1 us, and blocks read from a memory card hold 16 good bytes in a row for such a uart |
| i2c/eeprom_24xx/onsemi_cat24c256/glasgow-firmware-flash | i2c | uart data1 1000000 turned after 3 ms | uart data1 1000000 turned after 11.5 ms | uart data1 1000000 turned after 11.5 ms | sampled too slowly for our rule, so data seems to move at odd times |
| spi/spiflash/winbond_w25q80d/chip_erase_and_writes | spi | uart data1 921600 turned after 6.96 ms | right | no name | sampled too slowly for our rule, so data seems to move at odd times |
| avr_pdi/atxmega128a1/atxmega128a1-pdi-flash-write-blinky | avr_pdi | uart data0 1000000 turned after 74.9 ms | no name | no name | pdi sends frames of a uart beside a clock of 1 MHz, and these fit an inverted one too |
| i2c/eeprom_24xx/onsemi_cat24c256/glasgow-firmware-flash_snippet | i2c | uart data3 1000000 turned after 4.12 ms | no name | uart data3 1000000 turned after 6.21 ms | sampled too slowly for our rule, so data seems to move at odd times |
| spi/adxl345/adxl345_registers | spi | right | spi clk3 data0 cs1 after 7.23 ms | right | a data wire is low through two whole frames and high between these, so this wire reads as a select |
| spi/rfm12/rfm12 | spi | right | spi clk0 data3 cs2 after 629 ms | right | a data wire is low through two whole frames and high between these, so this wire reads as a select |
| swd/stlinkv2_win_utility/stm32f429zit6_erase_bank2 | swd | no name | i2c sda2 scl0 after 1,034 ms | i2c sda2 scl0 after 1,034 ms | sampled too slowly for our rule, so data seems to move at odd times |
| dsi/rako_wda-600/rako_wda-600_dsi | dsi | no name | uart data0 1200 turned after 414 ms | uart data0 1200 turned after 414 ms | half a bit of dsi is 0.83 ms long, so these fit bits of a uart at 1200 baud |
| jtag/olimex_stm32-h103/olimex_stm32-h103_cmd_stm32f1x_options_read_0_10s | jtag | no name | jtag tck1 tms0 tdo3 tdi2 after 1,321 ms | no name | tdo rests high between scans, so tdo reads as tms, and a word which a debugger writes reads as an id |
| display/st7735/st7735_unknown_command_snippet | st7735 | no name | spi clk0 data1 cs3 after 1,714 ms | spi clk0 data1 cs3 after 1,714 ms | these three wires do carry spi, but a fourth wire tells commands from data, so our rule counts any name as wrong |
| jtag/olimex_stm32-h103/olimex_stm32-h103_flash_fancyblink | jtag | right | jtag tck0 tms1 tdo3 tdi2 after 305 ms | right | tdo rests high between scans, so tdo reads as tms, and a word which a debugger writes reads as an id |
| spi/cc1101/cc1101-read-write | spi | right | spi clk3 data1 cs2 after 0.424 ms | right | a data wire is low through two whole frames and high between these, so this wire reads as a select |
| jtag/olimex_stm32-h103/olimex_stm32-h103_init_10s | jtag | right | jtag tck1 tms2 tdo3 tdi0 after 217 ms | no name | tdo rests high between scans, so tdo reads as tms, and a word which a debugger writes reads as an id |
| jtag/glyn_tonga2/glyn_tonga2_reset | jtag | no name | spi clk2 data0 cs3 after 131 ms | no name | sampled too slowly for our rule, so data seems to move at odd times |
| jtag/olimex_stm32-h103/olimex_stm32-h103_init_reset_init_10s | jtag | right | jtag tck0 tms1 tdo3 tdi2 after 312 ms | no name | tdo rests high between scans, so tdo reads as tms, and a word which a debugger writes reads as an id |

## In our Lab

Visitors can open a recording of their own in [our Lab](https://asic2027.netlify.app/lab.html), and a [script of ours](../web/test/strangers.mjs) opened all 601 recordings of this collection there too, with our page's own code and with no wire chosen by hand. Our Lab puts up to four channels which change on our four wires, takes those with a name of a bus wire first if a file has more, such as SCL or MOSI, and plays up to 60 ms of a file at a time, or more of a slow file. Our script goes on for up to five such parts. A name is right here if its protocol is, and this count leaves wires unchecked.

| traffic | recordings | right, another name, no name with adecd80 | with 58235dbc |
|---|---|---|---|
| uart | 87 | 74, 0, 13 | 75, 0, 12 |
| i2c | 144 | 95, 5, 44 | 117, 3, 24 |
| spi | 71 | 23, 0, 48 | 21, 0, 50 |
| swd | 28 | 6, 0, 22 | 6, 0, 22 |
| jtag | 18 | 3, 0, 15 | 3, 0, 15 |
| usb | 15 | 14, 0, 1 | 14, 0, 1 |
| can | 15 | 7, 0, 8 | 7, 0, 8 |
| ps2 | 2 | 2, 0, 0 | 2, 0, 0 |
| all nine | 380 | 224, 5, 151 | 245, 3, 132 |
| other protocols | 149 | 0, 4, 145 | 0, 5, 144 |
| uart at another rate or word length | 50 | 8, 0, 42 | 14, 0, 36 |
| usb full speed, spi without a low select, and unknown | 22 | 0, 0, 22 | 0, 0, 22 |

Of 5 i2c recordings with another name two hold usb as well, and our chip named this usb with both wires as each file calls them. Two more were sampled too slowly for our rule, and in one a write protect wire passed for a select. Commit 58235dbc names this last one right and gives one slow one no name, but also calls [dsi of a lamp](https://github.com/sigrokproject/sigrok-dumps/tree/master/dsi/rako_wda-600) a uart at 1,200 baud, which adecd80 did not.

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
| [j1850 vpw](../programs/j1850.s) | 1 | 1 | 0 | 1 | 14 | 0 | 0 | 144 |
| [step motor](../signals/step_tap.s) | 1 | 1 | 1 | 1 | 738 | 0 | 0 | 0 |
| [wiegand](../signals/wiegand_tap.s) | 1 | 1 | 0 | 1 | 2 | 0 | 0 | 0 |
| all | 156 | 601 | 530 | 589 | 2,471,335 | 14,889 | 3,166 | 3,578 |

Our programs output every message in 589 of 601 recordings of 156 devices, and 14,889 of 2,471,335 messages are missing and 3,166 are wrong. Another 59 recordings were not complete at first, because of faults in our own listeners, which we repaired after this first result. Left out are 41 made by software, 17 of can fd and faster usb, which no program of ours speaks, 14 in which sigrok finds nothing, 6 without a sample rate.

| why words are missing or wrong | fault of | recordings |
|---|---|---|
| sampled too slowly for our rule | recording | 3 jtag, 2 can, 1 spi, 1 uart, 1 usb low speed |
| 4 of 249,624 bits differ, each a last one before a rest, and sigrok reads a 1 there although this pulse lasts 500 ns while every other 1 lasts 750 ns | sigrok | 1 ws2812 leds |
| one of 17 signatures differs, and 8 of 100 data changes come in same sample as a clock edge | recording | 1 hp signature |
| clock pulses of 20 ns, while our chip reads spi up to 20 MHz with pulses of 25 ns | chip | 1 spi |
| clock pulses of 10 ns, while our chip reads spi up to 20 MHz with pulses of 25 ns | chip | 1 spi |

After a first result we also changed what counts for four protocols, since a sigrok decoder guesses after a gap or a false pulse. A dcf77 minute needs right parities and a time which exists, a j1850 message needs a right crc, a pjdl frame needs at least one byte, and a digit which sigrok writes as U in a pt2262 message matches any digit of ours. A sigrok decoder stops after three messages of our one j1850 recording, so 144 words which follow count as extra.

Chameleon [publishes](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/a20d1d2931cbd54cdab3b4ef4365dbd291ae78cf/docs/recordings.md) such a count for programs of a chip in simulation, and a table below holds only recordings both teams played. Chameleon plays 250 ms of a uart and shortens silences, and answers as a device on i2c and spi, while we play 2 to 6 s of each recording unchanged and only listen. Two exceptions are dcf77, which both teams play 1,000 times faster, and remotes, where we add 10 ms of silence since some recordings start inside a first pulse.

| name used by Chameleon | recordings of both | complete at first by ours | complete now by ours | complete by theirs |
|---|---|---|---|---|
| cec | 5 | 5 | 5 | 5 |
| usb power delivery | 9 | 8 | 9 | 7 |
| qi | 2 | 2 | 2 | 2 |
| can | 8 | 6 | 6 | 6 |
| sae j1850 vpw | 1 | 0 | 1 | 0 |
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
| all | 403 | 363 | 401 | 372 |

## Damaged signals

We made these recordings worse on purpose and played each one once more with nine.s of round two, up to 0.5 s after a first change. 17 of 320 recordings hold too little within this time, so 303 are left. Each cell counts right, wrong and no name.

| traffic | recordings | none | glitches | lost | drift | jitter |
|---|---|---|---|---|---|---|
| uart | 78 | 68, 0, 10 | 68, 0, 10 | 56, 0, 22 | 52, 1, 25 | 67, 0, 11 |
| uart at five rates added later | 28 | 8, 0, 20 | 7, 0, 21 | 6, 0, 22 | 5, 0, 23 | 8, 0, 20 |
| spi | 33 | 11, 2, 20 | 11, 2, 20 | 12, 1, 20 | 11, 2, 20 | 4, 0, 29 |
| i2c | 125 | 84, 0, 41 | 52, 0, 73 | 53, 0, 72 | 86, 0, 39 | 46, 0, 79 |
| usb | 11 | 10, 0, 1 | 10, 0, 1 | 10, 0, 1 | 10, 0, 1 | 10, 0, 1 |
| jtag | 9 | 0, 3, 6 | 1, 2, 6 | 0, 3, 6 | 0, 3, 6 | 0, 1, 8 |
| swd | 3 | 3, 0, 0 | 3, 0, 0 | 3, 0, 0 | 3, 0, 0 | 1, 0, 2 |
| ps2 | 2 | 2, 0, 0 | 2, 0, 0 | 0, 0, 2 | 2, 0, 0 | 2, 0, 0 |
| can | 14 | 6, 0, 8 | 6, 0, 8 | 3, 0, 11 | 6, 0, 8 | 6, 0, 8 |
| all | 303 | 192, 5, 106 | 160, 4, 139 | 143, 4, 156 | 175, 6, 122 | 144, 1, 158 |

Words below come from recordings with a right name, and a sigrok decoder read same damaged levels.

| damage | what we change | right names | words sent | before our tape | missing later by our chip | wrong by our chip | extra by our chip | missing by sigrok | wrong by sigrok | extra by sigrok |
|---|---|---|---|---|---|---|---|---|---|---|
| none | as recorded | 192 | 59,228 | 1,958 | 104 | 0 | 0 | 0 | 0 | 0 |
| glitches | a pulse of 1 to 3 clocks added for every 200 edges | 160 | 61,926 | 2,003 | 11,988 | 10,229 | 3,950 | 6,868 | 12,514 | 6,347 |
| lost | a pulse left out for every 200 edges | 143 | 56,377 | 3,613 | 19,680 | 5,681 | 3,201 | 19,445 | 8,328 | 10,625 |
| drift | time runs up to 2% slower, then up to 2% faster | 175 | 58,780 | 2,122 | 131 | 0 | 0 | 174 | 1 | 0 |
| jitter | each edge up to 3 clocks early or late | 144 | 56,355 | 3,668 | 6,797 | 245 | 74 | 2,887 | 1,440 | 557 |

Drift takes a name from 19 uarts and from nothing else. Jitter takes a name from 38 of 66 i2c recordings which change sda in same sample as scl falls, and from none of 18 others. On swd a target changes swdio in same sample as swclk rises, and nine.s reads swdio right there, so jitter costs 3,139 words in one recording, while sigrok reads a target as swclk falls and loses none. No part of nine.s filters a glitch.

## Made traffic

A script of ours draws waves of 40 ms with random rates, modes, gaps and wire orders. Our chip starts at rest or up to 5.9 ms into traffic, while wires nobody uses stand still or carry noise, but spi and jtag leave no wire free.

We finished commit adecd80 and pushed this commit first, and only then 864 new cases ran once, from seeds 10000 to 10023, and up to 10047 for spi and jtag, so a table below is a blind test because no version had played these before.

| traffic | cases | right | no name | wrong | middle time from rest | middle time in mid traffic | longest time | every later word right | of these from a first word on |
|---|---|---|---|---|---|---|---|---|---|
| uart | 96 | 91 | 5 | 0 | 4.11 ms | 6.41 ms | 53.2 ms | 91 | 40 |
| spi | 96 | 94 | 2 | 0 | 1.88 ms | 1.47 ms | 35.4 ms | 75 | 12 |
| i2c | 96 | 93 | 3 | 0 | 2.08 ms | 3.87 ms | 37.5 ms | 93 | 32 |
| usb | 96 | 96 | 0 | 0 | 0.879 ms | 0.822 ms | 2.85 ms | 96 | 48 |
| ethernet | 96 | 96 | 0 | 0 | 0.675 ms | 0.336 ms | 16.3 ms | 96 | 31 |
| jtag | 96 | 96 | 0 | 0 | 0.619 ms | 0.169 ms | 4.89 ms | 96 | 46 |
| swd | 96 | 96 | 0 | 0 | 0.994 ms | 2.68 ms | 38.6 ms | 93 | 35 |
| ps2 | 96 | 93 | 3 | 0 | 6.32 ms | 10.7 ms | 20.9 ms | 93 | 47 |
| can | 96 | 95 | 1 | 0 | 2.27 ms | 2.73 ms | 28.8 ms | 95 | 46 |
| all | 864 | 850 | 14 | 0 | 1.48 ms | 1.49 ms | 53.2 ms | 828 | 337 |

| starts from | free wires | cases | right | no name | wrong |
|---|---|---|---|---|---|
| rest | still | 168 | 168 | 0 | 0 |
| rest | noise | 168 | 164 | 4 | 0 |
| rest | none | 96 | 96 | 0 | 0 |
| mid traffic | still | 168 | 166 | 2 | 0 |
| mid traffic | noise | 168 | 162 | 6 | 0 |
| mid traffic | none | 96 | 94 | 2 | 0 |

828 of 850 right names came with every later word as sent and 22 with a word nobody sent there. All 16 cases of spi at 5 MHz with frames of up to 129 bytes are among these, because such a frame holds 625,000 bytes a second while a host reads at most 312,500 words a second from our chip. 2 more with shorter frames lose words here too, and 16 of these 18 are whole on our C copy with a host which reads 1,250,000 words a second. In 6 cases, 3 of spi at 5 MHz and 3 of swd at 10 MHz, a frame or message ran while our chip told a name, and this one came out wrong.

Our host port now takes a host at 15 MHz, which reads 625,000 words a second. We played these 864 cases again with program 58235dbc, and of 851 right names 847 came whole with such a host in [run 53164298832](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53164298832), while 830 did with a host at 7.5 MHz in [run 53147407202](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53147407202). All 89 spi cases with a name are whole now, and 71 were before.

All 14 cases without a name get a right one on our C copy once traffic goes on, after 43 to 386 ms. Of these 10 have noise on a free wire, which takes room on our tape, and each of these 10 waves got a right name where free wires stood still.

### Larger blind test

No wrong name in 864 cases still allows a few in a thousand, so we play ten times as many. We pushed these rules before a lottery drew its number, and we publish a first result, whatever comes out.

| Part | Fixed before |
|---|---|
| Chip | `src` at commit 6501428 |
| Program | `programs/nine.s` at commit adecd80, which we do not change any more |
| Generator and judge | `signals` at commit 070ce6d |
| Lottery | [drand](https://drand.love) quicknet, round 35237512, due December 29, 2026, 03:45:00 UTC |
| Seeds | first eight hex digits of `randomness` in this round are a first seed, and 239 next ones follow |
| Cases | 8,640, which are 240 seeds for each of nine protocols, from rest and in mid traffic, with still and with noisy free wires |

We count right, wrong and no name [as everywhere on this page](#what-counts), and each wave lasts 40 ms. Spi and jtag leave no wire free, so 240 more seeds stand in for noisy wires there. One command starts all of this.

```
gh workflow run blind.yaml -f first=round35237512 -f count=240
```

This round drew [786f2b54...](https://api.drand.sh/52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971/public/35237512), so 2020551508 is a first seed, and [run 52438548801](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52438548801) had started 37 minutes before.

| traffic | cases | right | no name | wrong | middle time from rest | middle time in mid traffic | longest time | every later word right | of these from a first word on |
|---|---|---|---|---|---|---|---|---|---|
| uart | 960 | 881 | 78 | 1 | 5.95 ms | 4.14 ms | 45.4 ms | 881 | 376 |
| spi | 960 | 922 | 38 | 0 | 1.59 ms | 1.27 ms | 47.9 ms | 800 | 143 |
| i2c | 960 | 936 | 24 | 0 | 2.06 ms | 2.88 ms | 45.4 ms | 932 | 343 |
| usb | 960 | 960 | 0 | 0 | 1.08 ms | 0.968 ms | 2.98 ms | 960 | 480 |
| ethernet | 960 | 960 | 0 | 0 | 0.720 ms | 0.561 ms | 19.9 ms | 959 | 298 |
| jtag | 960 | 960 | 0 | 0 | 0.654 ms | 0.238 ms | 9.52 ms | 960 | 469 |
| swd | 960 | 955 | 5 | 0 | 0.865 ms | 0.859 ms | 39.8 ms | 946 | 382 |
| ps2 | 960 | 941 | 19 | 0 | 6.36 ms | 10.7 ms | 22.8 ms | 941 | 466 |
| can | 960 | 960 | 0 | 0 | 1.89 ms | 1.68 ms | 21.3 ms | 960 | 476 |
| all | 8,640 | 8,475 | 164 | 1 | 1.39 ms | 1.40 ms | 47.9 ms | 8,339 | 3,433 |

| starts from | free wires | cases | right | no name | wrong |
|---|---|---|---|---|---|
| rest | still | 1,680 | 1,673 | 7 | 0 |
| rest | noise | 1,680 | 1,635 | 45 | 0 |
| rest | none | 960 | 945 | 15 | 0 |
| mid traffic | still | 1,680 | 1,660 | 20 | 0 |
| mid traffic | noise | 1,680 | 1,625 | 54 | 1 |
| mid traffic | none | 960 | 937 | 23 | 0 |

Our only wrong name is an inverted uart at 57,600 baud, seed 2020551720, which our chip took for i2c after 6.94 ms. A free wire beside this uart changed by chance every 0.06 to 0.34 ms, and through one message with three answered bytes both wires moved as scl and sda do. More answered bytes before a name would avoid this and would also make every i2c name later, and `nine.s` stays as this test found our program.

Slow lines hold few bytes in 40 ms, so 63 of 78 uarts without a name run at 9,600 or 19,200 baud, 24 of 38 such spi cases at 100 kHz and 15 of 24 such i2c cases at 50 kHz, and 99 of all 164 have noise on free wires. In [run 52452516517](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52452516517) traffic of all 164 goes on, and 140 of these get a right name after 38 to 467 ms and none a wrong one, while 24 uarts at 9,600 or 19,200 baud still have no name after 800 ms, 19 of these beside noise.

136 right names came with a word nobody sent or with traffic which stopped, 120 of these on spi at 5 MHz and 9 on swd at 10 MHz, for reasons given above.

If more such cases follow, right names lie between 97.8 and 98.4 percent, missing names between 1.6 and 2.2 percent and wrong names below 0.07 percent, each with 95 percent confidence.

### Same cases with two versions

Cases from seeds 9000 to 9023, and up to 9047 for spi and jtag, were played by older versions too, and we chose between versions on seeds 9200 to 9605, so this second table compares programs and is no blind test. We write nine.s with a faster copy of our chip in C, and 9 of 864 cases by f22b015 gave another answer or time there than on our Verilog.

| traffic | cases | right, wrong, no name with f22b015 | right, wrong, no name with adecd80 | middle time with f22b015 | middle time with adecd80 |
|---|---|---|---|---|---|
| uart | 96 | 83, 0, 13 | 83, 0, 13 | 5.77 ms | 5.81 ms |
| spi | 96 | 91, 0, 5 | 90, 0, 6 | 1.46 ms | 1.49 ms |
| i2c | 96 | 93, 0, 3 | 91, 0, 5 | 2.29 ms | 2.24 ms |
| usb | 96 | 96, 0, 0 | 96, 0, 0 | 0.977 ms | 0.986 ms |
| ethernet | 96 | 96, 0, 0 | 96, 0, 0 | 0.581 ms | 0.581 ms |
| jtag | 96 | 96, 0, 0 | 96, 0, 0 | 0.483 ms | 0.505 ms |
| swd | 96 | 94, 1, 1 | 96, 0, 0 | 0.665 ms | 0.677 ms |
| ps2 | 96 | 96, 0, 0 | 96, 0, 0 | 10.4 ms | 10.1 ms |
| can | 96 | 95, 1, 0 | 95, 1, 0 | 2.39 ms | 2.4 ms |
| all | 864 | 840, 2, 22 | 839, 1, 24 | 1.44 ms | 1.46 ms |

## Fresh recordings

`nine.s` is tuned on recordings of sigrok-dumps, so we also look for recordings which nobody here has played. We push this rule and each list before a first play, and chip and program stay at commits 6501428 and adecd80.

1. We searched GitHub for files ending in .sr on December 29, 2026, and left out each file which sigrok-dumps holds. [fresh_files.csv](signals/fresh_files.csv) lists 2,445 others in 267 repositories.
2. Only an owner of a recording says which protocol it holds, by names of wires, by a file name or by a text beside this file. [fresh_kinds.csv](signals/fresh_kinds.csv) names this source for each of 651 cases in 617 files, since some files hold two or three buses.
3. [fresh_left.csv](signals/fresh_left.csv) gives a reason for each of 1,828 other files. 628 hold no protocol which a text makes clear, 225 belong to other entries in this contest, 65 were made by software, 52 hold no data, in 59 named wires never move, in 9 over four wires move, and one repeats data of another. At most ten recordings of one repository count for a protocol, in order of blob ids, so nobody picks, and this leaves out 789 more.
4. Wires and rate come from names of wires, or else from a sigrok decoder for this protocol. A script tries every order of wires which move and every rate which fits pulses of a wire, counts one for each word and takes off twenty for each complaint, and keeps a best try.
5. A recording is left out if a decoder complains once in twenty words or more often, if another order, rate or polarity scores half as much or more, if a rate is not within 3 percent of one in common use, or if levels are shorter than a bit or none lasts one bit, because seven bits also read as eight at a lower rate, one word reads as two at a higher rate, and some lines change their rate. Then nobody can say what is true. We tried this on 407 recordings of sigrok-dumps whose wires are known. Our script is sure about 330 of these and finds wires and rate of our list in 327, and in 2 of 3 others a file name agrees with our script.
6. Protocols built on uart bytes, such as modbus, lin, midi or lego sensors, count as uart. Spi without a select, and all other protocols, stand apart, and no name is right for these.
7. Rules 3 to 8 of [our first recordings](#which-recordings) hold here too.
8. Before a first play a script counts with sigrok decoders which recordings hold enough for a name by our [list of needs](protocols.md#names-of-unknown-wires), and our table shows both counts.
9. [fresh_truth.csv](signals/fresh_truth.csv) holds wires and rate of each case, or a reason against this case. Of 411 cases in our nine protocols 326 from 84 repositories pass rule 5. 72 give a decoder too few clean words, 10 fit two tries, 2 have no level of one bit and 1 has a rate nobody uses. 18 lie below our sample rate, so our main table holds 308 from 81 repositories, and 260 of these hold enough for a name. 240 more cases from 52 repositories hold other traffic.
10. Each recording plays once, and we publish what comes out.

[One run](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52463446788) played all of these, and [fresh_played.csv](signals/fresh_played.csv) holds each answer.

| traffic | repositories | recordings | right | wrong | no name | hold enough | of these right |
|---|---|---|---|---|---|---|---|
| uart | 40 | 157 | 81 | 7 | 69 | 132 | 80 |
| spi | 22 | 52 | 28 | 1 | 23 | 45 | 28 |
| i2c | 32 | 85 | 53 | 0 | 32 | 71 | 53 |
| jtag | 1 | 6 | 2 | 0 | 4 | 4 | 2 |
| usb | 1 | 3 | 3 | 0 | 0 | 3 | 3 |
| can | 3 | 3 | 2 | 0 | 1 | 3 | 2 |
| swd | 1 | 2 | 0 | 0 | 2 | 2 | 0 |
| all of our nine | 81 | 308 | 169 | 8 | 131 | 260 | 168 |
| below our sample rate | 7 | 18 | 12 | 2 | 4 | 16 | 12 |
| other traffic | 52 | 240 | | 4 | 236 | | |

So 55 percent of these recordings got a right name, while 66 percent of those we had tuned on did. 60 of 81 repositories have a right name and 5 a wrong one. A middle right name came after 7.43 ms, and 122 of 169 came with every later word right.

All 8 wrong names say uart turned around. Our chip had a right wire and a right rate in 7 of these and read a uart upside down, and in one it took data of an spi for a uart. A uart which never pauses also reads as one turned around once two bits beside each other stay 0 and 1 in every byte, as in plain text, whose top bit is 0 before each stop bit. Our own waves have random bytes, so no blind test of ours had shown this. In other traffic an Infineon swi line passed as a uart 3 times and a floppy disk once.

Of 131 without a name 47 hold too little, 13 run at a rate or with a word length nine.s does not try, 45 change over 511 times before a right round comes, 8 send such long spi frames that two of these do not fit on our tape, and for 7 slow uarts a right round comes too seldom. 11 are left with other reasons, such as an spi clock of 33 MHz.

## Round four

All 8 wrong names among [fresh recordings](#fresh-recordings) say uart turned around, so nine.s of commit a9a14c1 names a uart only once a polarity is proven, by silence before a first byte, by a rest at an idle level or by failed readings upside down, as [protocols.md](protocols.md#names-of-unknown-wires) lists. We knew each case below before we finished this version, so these counts are tuned, and only [a second public lottery](#second-public-lottery) is a blind test. Results of commit adecd80 stay as before.

| we played | cases | right, wrong, no name with adecd80 | with a9a14c1 | middle time with adecd80 | with a9a14c1 | runs |
|---|---|---|---|---|---|---|
| [recordings of real devices](#nine-protocols) | 320 | 212, 0, 108 | 234, 0, 86 | 2.6 ms | 1.86 ms | [52426526169](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52426526169) and [52797928414](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52797928414) |
| [recordings of other protocols](#other-traffic) | 147 | 0, 2, 145 | 0, 0, 147 |  |  | [52426526169](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52426526169) and [52797928414](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52797928414) |
| [recordings below our sample rate](#recordings-below-our-sample-rate) | 59 | 18, 3, 38 | 21, 1, 37 | 28 ms | 9.34 ms | [52426526169](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52426526169) and [52797928414](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52797928414) |
| [recordings of 81 strangers](#fresh-recordings) | 308 | 169, 8, 131 | 207, 1, 100 | 7.43 ms | 9.57 ms | [52463446788](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52463446788) and [52889876675](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52889876675) |
| other traffic of 52 strangers | 240 | 0, 4, 236 | 0, 3, 237 |  |  | [52463446788](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52463446788) and [52889876675](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52889876675) |
| recordings of 7 strangers below our sample rate | 18 | 12, 2, 4 | 12, 2, 4 | 204 ms | 170 ms | [52463446788](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52463446788) and [52889876675](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52889876675) |
| [an earlier blind test](#made-traffic) | 864 | 850, 0, 14 | 851, 0, 13 | 1.48 ms | 1.5 ms | [52426526116](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52426526116) and [52830023474](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52830023474) |
| [devices drawn by a public lottery](#larger-blind-test) | 8,640 | 8,475, 1, 164 | 8,541, 1, 98 | 1.39 ms | 1.38 ms | [52438548801](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52438548801) and [52838832787](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52838832787) |
| uarts with text or two fixed bits, from seeds of this lottery | 1,920 | 1,608, 282, 30 | 1,759, 0, 161 | 4.41 ms | 4.17 ms | [52552921483](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52552921483) and [52983827753](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52983827753) |
| [traffic of our own tests](#traffic-of-our-own-tests) | 753 | 165, 7, 581 | 161, 7, 585 |  |  | [52908916077](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52908916077) |

7 of these 8 wrong names are right now, and one stays, an spi of [femtorv-tinytapeout-fpga](https://github.com/kevargaso/femtorv-tinytapeout-fpga) whose clock moves together with select, so no reading of spi fits, while mosi also reads as a uart at 1 Mbaud upside down. Two i2c recordings below our sample rate still get a name with sda and scl swapped, as before.

[made.py](../signals/made.py) can now send lines of text as well, and bytes in which two neighbour bits stay 0 and 1, and one in three of these streams never rests. Of 1,920 such uarts 282 had a wrong polarity in round three and 0 now, but a stream without rests whose fixed pair also fits upside down gets no name. 23 right names now come with a word nobody sent and 6 did before, because our chip begins inside a byte and text lines up late.

| uarts | cases | right, wrong, no name with adecd80 | with a9a14c1 | middle time with adecd80 | with a9a14c1 |
|---|---|---|---|---|---|
| lines of text | 640 | 559, 64, 17 | 626, 0, 14 | 5.87 ms | 4.05 ms |
| lines of text without rests | 320 | 245, 67, 8 | 313, 0, 7 | 6.1 ms | 6.68 ms |
| bytes with two fixed bits | 624 | 554, 66, 4 | 588, 0, 36 | 3.79 ms | 4.09 ms |
| bytes with two fixed bits, without rests | 336 | 250, 85, 1 | 232, 0, 104 | 3.78 ms | 3.99 ms |
| all | 1,920 | 1,608, 282, 30 | 1,759, 0, 161 | 4.41 ms | 4.17 ms |

Most new names on real devices are i2c, because a repeated start now counts and first looks at other protocols got shorter, and this table counts each protocol.

| traffic | recordings of real devices with adecd80 | with a9a14c1 | recordings of strangers with adecd80 | with a9a14c1 | lottery with adecd80 | with a9a14c1 |
|---|---|---|---|---|---|---|
| uart | 80, 0, 28 | 81, 0, 27 | 81, 7, 69 | 112, 0, 45 | 881, 1, 78 | 922, 1, 37 |
| spi | 15, 0, 19 | 12, 0, 22 | 28, 1, 23 | 25, 1, 26 | 922, 0, 38 | 922, 0, 38 |
| i2c | 93, 0, 43 | 118, 0, 18 | 53, 0, 32 | 62, 0, 23 | 936, 0, 24 | 945, 0, 15 |
| usb | 11, 0, 0 | 10, 0, 1 | 3, 0, 0 | 3, 0, 0 | 960, 0, 0 | 960, 0, 0 |
| ethernet |  |  |  |  | 960, 0, 0 | 960, 0, 0 |
| jtag | 2, 0, 10 | 3, 0, 9 | 2, 0, 4 | 2, 0, 4 | 960, 0, 0 | 960, 0, 0 |
| swd | 3, 0, 0 | 2, 0, 1 | 0, 0, 2 | 1, 0, 1 | 955, 0, 5 | 959, 0, 1 |
| ps2 | 2, 0, 0 | 2, 0, 0 |  |  | 941, 0, 19 | 953, 0, 7 |
| can | 6, 0, 8 | 6, 0, 8 | 2, 0, 1 | 2, 0, 1 | 960, 0, 0 | 960, 0, 0 |

### What round four cost

Among all recordings of real devices 33 gain a right name, 26 on i2c, 2 on uart, 2 on swd, 2 on jtag and 1 on spi, and 9 lose one. 7 of these 9 belong to our 320, with 1 of 11 on usb, one lies below our sample rate and one is a uart with bytes of 9 bits.

| recording | traffic | length | name with adecd80 after | why a9a14c1 has none |
|---|---|---|---|---|
| init.sr | swd | 0.062 s | 0.951 ms | over 511 changes pass before a right round |
| ssi32_watchdog.sr | spi | 0.01 s | 9.39 ms | good frames lie over 511 changes apart |
| uart_count_19200_9n1.sr | uart | 0.594 s | 460 ms | bytes of 9 bits, which no round holds |
| midi_multiple_keys.sr | uart | 2 s | 541 ms | over 511 changes pass before a right round |
| adns5020-cy7c63813_init.sr | spi | 0.993 s | 573 ms | over 511 changes pass before a right round |
| usb_reset_and_setup_lowspeed.sr | usb | 0.691 s | 630 ms | over 511 changes pass before a right round |
| stm32f429zit6_blank_check_is_blank.sr | swd | 2 s | 985 ms | recorded below our sample rate |
| olimex_stm32-h103_cmd_reset_10s.sr | jtag | 2 s | 1,486 ms | over 511 changes pass before a right round |
| max7219_4x_cascaded_chips.sr | spi | 1.64 s | 1,590 ms | over 511 changes pass before a right round |

7 of these names came only after 0.46 to 1.6 s in round three. Both versions spend two rounds on uarts at 4,800 baud and slower, in which nothing else gets a name, and after a lone first change these ran from 0.31 to 0.73 s in round three and run from 0.21 to 1.07 s now, so a short call can fall into this gap.

Among all recordings by strangers 46 gain a right name, 33 on uart, 11 on i2c, 1 on swd and 1 on spi, and 8 lose one. Of 45 which change over 511 times before a right round came in round three 25 have a right name now.

| recording | from | traffic | length | name with adecd80 after | why a9a14c1 has none |
|---|---|---|---|---|---|
| TPM_STARTUP.sr | tim20190215/Protocol_Decoder | spi | 0.005 s | 1.13 ms | a clock of 33 MHz, over 10 MHz which our program reads |
| TPM_READ_PCR_0.sr | tim20190215/Protocol_Decoder | spi | 0.007 s | 7.14 ms | a clock of 33 MHz, over 10 MHz which our program reads |
| spi_2MHz.sr | Marios-Dimopoulos/stm32-freertos-iot-gateway | spi | 0.011 s | 12.1 ms | over 511 changes pass before a right round |
| swd-capture.sr | gty77663/CC2340-unlock | swd | 2 s | 139 ms | over 511 changes pass before a right round |
| raw.sr | serpis/mabu2 | uart | 2 s | 461 ms | over 511 changes pass before a right round |
| uc1611s_spi_demo.sr | tuhde/Periph | spi | 2 s | 667 ms | over 511 changes pass before a right round |
| fygimbal-power-on.sr | mudaltsov/fygimbal | uart | 2 s | 694 ms | over 511 changes pass before a right round |
| SSD1331 Init and Pattern.sr | tuhde/Periph | spi | 1.25 s | 1,073 ms | over 511 changes pass before a right round |

In our public lottery 113 cases gain a right name, 47 on uart, 26 on spi, 20 on i2c, 15 on ps2 and 5 on swd, and 47 lose one, 26 on spi, 11 on i2c, 6 on uart, 3 on ps2 and 1 on swd, and 19 of these 26 spi cases send long frames at 100 kHz. Our only wrong name there stays as before, an inverted uart at 57,600 baud, seed 2020551720, which reads as i2c together with a noisy wire.

Of 4,320 lottery cases from rest 3,433 came through from a first word on in round three and 3,381 do now, which is uart 376 to 340, spi 143 to 104, i2c 343 to 420, jtag 469 to 432, swd 382 to 353, ps2 466 to 477, can 476 to 477. Our first pass takes about 0.1 ms longer, and a uart whose polarity needs more bytes gets a name after our tape has lost a first word.

Of 753 cases in tests of our own 7 gain a right name, 2 on can, 1 on i2c, 1 on uart, 1 on spi, 1 on swd and 1 on usb, and 11 lose one, 4 on uart, 3 on usb, 2 on can, 1 on i2c and 1 on spi, while a fair coin splits 18 throws as unevenly in 48 of 100 tries. This count leaves out 7 files which test parts of our chip, our naming program or many protocols at once. Each version tells 7 names in traffic of other protocols, and 5 of these are right, since [test_dshot.py](../test/test_dshot.py) also sends letters at 1 Mbaud on a neighbour wire. Two wrong ones of adecd80 are i2c for a tm1637 display, and wrong ones of a9a14c1 are one of these and a uart for xy2_100 at 1 MHz, whose status word of 20 bits stays as before and so reads as two bytes at 1 Mbaud.

Traffic with little to go by gets a name later or not at all, and this table shows both versions on such tries, played by [slow.py](../signals/slow.py) in run [52830340781](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52830340781). Text without rests came out upside down in 18 of 36 tries in round three and in none now, but a name comes 0.6 to 1.4 s later. At 250 kHz our tape of 511 changes holds 1.02 ms of a clock, so a debug session behind a long reset needs a second look before this, which came after 1.00 ms in round three and comes after 1.14 ms now.

| traffic | rate | tries | right, wrong, no name with adecd80 | with a9a14c1 | middle time with adecd80 | longest | middle time with a9a14c1 | longest | most bytes before a name with a9a14c1 | first id told with adecd80 | with a9a14c1 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| uart, random bytes without a rest | 4,800 baud | 12 | 12, 0, 0 | 12, 0, 0 | 134 ms | 246 ms | 255 ms | 494 ms | 236 |  |  |
| uart, random bytes without a rest | 2,400 baud | 12 | 12, 0, 0 | 12, 0, 0 | 168 ms | 283 ms | 298 ms | 510 ms | 122 |  |  |
| uart, random bytes without a rest | 1,200 baud | 12 | 12, 0, 0 | 12, 0, 0 | 239 ms | 342 ms | 378 ms | 600 ms | 71 |  |  |
| uart, lines of text without a rest | 4,800 baud | 12 | 6, 6, 0 | 12, 0, 0 | 34.1 ms | 54.6 ms | 716 ms | 1,150 ms | 551 |  |  |
| uart, lines of text without a rest | 2,400 baud | 12 | 6, 6, 0 | 12, 0, 0 | 58.3 ms | 92.1 ms | 1,013 ms | 2,340 ms | 561 |  |  |
| uart, lines of text without a rest | 1,200 baud | 12 | 6, 6, 0 | 12, 0, 0 | 127 ms | 205 ms | 1,447 ms | 1,655 ms | 199 |  |  |
| uart, 14 random bytes and then 0.3 s of rest | 4,800 baud | 12 | 12, 0, 0 | 12, 0, 0 | 350 ms | 641 ms | 434 ms | 974 ms | 42 |  |  |
| uart, 14 random bytes and then 0.3 s of rest | 2,400 baud | 12 | 12, 0, 0 | 12, 0, 0 | 491 ms | 2,567 ms | 638 ms | 985 ms | 42 |  |  |
| uart, 14 random bytes and then 0.3 s of rest | 1,200 baud | 12 | 10, 1, 1 | 12, 0, 0 | 1,048 ms | 20,092 ms | 641 ms | 6,592 ms | 215 |  |  |
| jtag, one session and then silence | 4,000 kHz | 40 | 38, 0, 2 | 38, 0, 2 | 0.202 ms | 0.344 ms | 0.224 ms | 0.388 ms |  | 38 | 38 |
| jtag, one session and then silence | 1,000 kHz | 40 | 38, 0, 2 | 38, 0, 2 | 0.248 ms | 0.408 ms | 0.281 ms | 0.452 ms |  | 38 | 38 |
| jtag, one session and then silence | 500 kHz | 40 | 38, 0, 2 | 38, 0, 2 | 0.34 ms | 0.52 ms | 0.34 ms | 0.564 ms |  | 38 | 38 |
| jtag, one session and then silence | 250 kHz | 40 | 37, 0, 3 | 30, 0, 10 | 0.993 ms | 1.17 ms | 0.524 ms | 1.36 ms |  | 37 | 30 |
| swd, one session and then silence | 4,000 kHz | 40 | 40, 0, 0 | 40, 0, 0 | 0.238 ms | 0.363 ms | 0.238 ms | 0.363 ms |  | 40 | 40 |
| swd, one session and then silence | 1,000 kHz | 40 | 40, 0, 0 | 40, 0, 0 | 0.321 ms | 0.475 ms | 0.321 ms | 0.475 ms |  | 40 | 40 |
| swd, one session and then silence | 500 kHz | 40 | 32, 0, 8 | 40, 0, 0 | 0.446 ms | 1.89 ms | 0.469 ms | 0.699 ms |  | 31 | 40 |
| swd, one session and then silence | 250 kHz | 40 | 39, 0, 1 | 30, 0, 10 | 1.07 ms | 1.18 ms | 0.907 ms | 4.05 ms |  | 39 | 29 |
| swd without a pause | 800 kHz | 8 | 8, 0, 0 | 8, 0, 0 | 0.479 ms | 0.523 ms | 0.479 ms | 0.523 ms |  | 8 | 8 |
| swd without a pause | 600 kHz | 8 | 8, 0, 0 | 8, 0, 0 | 0.553 ms | 0.596 ms | 0.553 ms | 0.596 ms |  | 8 | 8 |
| swd without a pause | 500 kHz | 8 | 8, 0, 0 | 8, 0, 0 | 0.613 ms | 6.68 ms | 0.613 ms | 0.699 ms |  | 5 | 8 |
| swd without a pause | 400 kHz | 8 | 8, 0, 0 | 7, 0, 1 | 5.54 ms | 5.93 ms | 0.702 ms | 2.62 ms |  | 0 | 4 |
| swd without a pause | 300 kHz | 8 | 6, 0, 2 | 5, 0, 3 | 5.27 ms | 5.34 ms | 1.84 ms | 1.87 ms |  | 0 | 0 |
| swd without a pause | 250 kHz | 8 | 8, 0, 0 | 8, 0, 0 | 1.16 ms | 1.18 ms | 9.75 ms | 10.9 ms |  | 8 | 1 |
| swd without a pause | 200 kHz | 8 | 8, 0, 0 | 8, 0, 0 | 9.09 ms | 10.6 ms | 1.38 ms | 1.39 ms |  | 0 | 8 |

| still open | why |
|---|---|
| a uart which sends 128 odd bytes in a row without a rest | in 8.8 of 100,000 such runs of random bytes all 128 also read as text upside down, and then a name has a wrong polarity |
| a uart without a rest whose fixed bits also fit upside down | only a rest at an idle level tells a polarity, so this uart gets no name |
| 8 recordings of strangers with long spi frames | a name needs two frames, and two of these do not fit into 511 changes |
| 3 recordings of infineon swi with a name of a uart | a second check of each byte would cost names at 9,600 and 19,200 baud |
| 12 recordings of strangers at 7,812 baud | no round holds this rate, and one more round has no room in our program |

### Second public lottery

Our program changed after a first blind test, so a second lottery draws cases nobody has played. We pushed these rules before this lottery drew a number, and we publish a first result, whatever comes out.

| Part | Fixed before |
|---|---|
| Chip | `src` at commit 6501428 |
| Program | `programs/nine.s` at commit a9a14c1 |
| Generator and judge | `signals` at commit 82242b6 |
| Lottery | [drand](https://drand.love) quicknet, round 35290012, due December 30, 2026, 23:30:00 UTC |
| Seeds | first eight hex digits of `randomness` in this round are a first seed, and 239 next ones follow |
| Cases | 10,560, which are 240 seeds for each of nine protocols and for two more kinds of uart, from rest and in mid traffic, with still and with noisy free wires |

These two kinds send lines of text, or bytes in which two neighbour bits stay 0 and 1, and one in three of these streams never pauses, because just such traffic also reads upside down. Such a wave lasts as long as 1,500 bytes do, but at least 40 ms. All else is as in our [larger blind test](#larger-blind-test), and one command starts this.

```
gh workflow run blind.yaml -f first=round35290012 -f count=240 -f kinds=uart,spi,i2c,usb,eth,jtag,swd,ps2,can,text,pairs
```

This round drew [f08f6f55...](https://api.drand.sh/52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971/public/35290012), so 4035931989 is a first seed, and [run 52860180058](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52860180058) had started 15 minutes before.

| traffic | cases | right | no name | wrong | middle time from rest | middle time in mid traffic | longest time | every later word right | of these from a first word on |
|---|---|---|---|---|---|---|---|---|---|
| uart | 960 | 943 | 17 | 0 | 4.1 ms | 3.71 ms | 56.4 ms | 940 | 328 |
| spi | 960 | 925 | 35 | 0 | 2.53 ms | 2.06 ms | 62.6 ms | 782 | 112 |
| i2c | 960 | 940 | 20 | 0 | 1.44 ms | 2.21 ms | 52.1 ms | 936 | 420 |
| usb | 960 | 960 | 0 | 0 | 1.07 ms | 1.07 ms | 17.6 ms | 960 | 480 |
| ethernet | 960 | 960 | 0 | 0 | 0.698 ms | 0.545 ms | 20.4 ms | 958 | 302 |
| jtag | 960 | 960 | 0 | 0 | 0.648 ms | 0.248 ms | 19.6 ms | 958 | 441 |
| swd | 960 | 959 | 1 | 0 | 0.833 ms | 0.756 ms | 38.8 ms | 951 | 338 |
| ps2 | 960 | 957 | 3 | 0 | 6.45 ms | 6.41 ms | 43 ms | 957 | 476 |
| can | 960 | 959 | 1 | 0 | 1.81 ms | 2.08 ms | 18.9 ms | 959 | 474 |
| uart, lines of text | 668 | 653 | 15 | 0 | 4.05 ms | 5.58 ms | 990 ms | 636 | 210 |
| uart, lines of text without rests | 292 | 286 | 6 | 0 | 2.5 ms | 4.16 ms | 871 ms | 270 | 86 |
| uart, bytes with two fixed bits | 584 | 552 | 32 | 0 | 3.72 ms | 6.26 ms | 1,722 ms | 543 | 186 |
| uart, bytes with two fixed bits, without rests | 376 | 228 | 148 | 0 | 2.24 ms | 4.14 ms | 1,564 ms | 224 | 89 |
| all | 10,560 | 10,282 | 278 | 0 | 1.7 ms | 1.86 ms | 1,722 ms | 10,074 | 3,942 |

| starts from | free wires | cases | right | no name | wrong |
|---|---|---|---|---|---|
| rest | still | 2,160 | 2,132 | 28 | 0 |
| rest | noise | 2,160 | 2,103 | 57 | 0 |
| rest | none | 960 | 947 | 13 | 0 |
| mid traffic | still | 2,160 | 2,090 | 70 | 0 |
| mid traffic | noise | 2,160 | 2,072 | 88 | 0 |
| mid traffic | none | 960 | 938 | 22 | 0 |

No name is wrong in this lottery. Our nine protocols alone have 8,563 right names of 8,640 and 77 missing ones, while other seeds of our first lottery gave adecd80 8,475 right names, 164 missing ones and 1 wrong one.

Of all 278 missing names 148 belong to bytes with two fixed bits and no rest, which also fit upside down, and 145 have noise on free wires. Slow lines hold few bytes in 40 ms, so 31 of 35 spi cases without a name run at 100 kHz and 17 of 20 such i2c cases at 50 kHz.

208 right names came with a word nobody sent or with traffic which stopped, 134 of these on spi at 5 MHz and 8 on swd at 10 MHz for [reasons given above](#made-traffic). 31 more are lines of text, where our chip begins inside a byte and tells odd words until bytes line up. Our judge accepts 8 such words, and five of six cases we traced on our C copy told 10 to 22, while a sixth came whole there.

If more such cases follow, right names lie between 97.0 and 97.7 percent, missing names between 2.3 and 3.0 percent and wrong names below 0.04 percent, each with 95 percent confidence.

## Round five

Finished gates played our newest tests of a9a14c1 and gave an unknown level on a pin in 2 of 17 text cases in [run 52997191082](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52997191082), because a guess for a uart compared a first byte with a word nobody had set. So we listed every read of a word or a register which a thread never sets, and found a second one which matters more. A guess for i2c makes copies of itself, and a copy in a slot which no other guess of this round had used took a name out of an empty page. This needs an address with a single 1, such as 0x40 of many sensors, a register number of 0, two other wires which rest low, and reads whose last byte gets no answer. Our own i2c traffic had only written, so no test and no lottery case held such a read, and 10,282 of 10,560 stays true for a9a14c1 but says nothing about such a sensor.

Commit 23d8ea45 repairs both, and [slow.py](../signals/slow.py) plays 200 such sensors at each rate, [run 53052825278](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53052825278).

| right names of 200 | 400 kHz | 100 kHz | 50 kHz |
|---|---|---|---|
| adecd80, before round four | 200 | 200 | 200 |
| a9a14c1, round four | 200 | 0, all others wrong | 0, all others wrong |
| 23d8ea45, round five | 200 | 200 | 200 |

A rehearsal with bytes of our first board visit then lost 7 of 42 bytes sent after a name at 2,400 baud, in [run 53089498999](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53089498999). Since commit a9a14c1 our chip wanted 8 good bytes in a row after a name in mid traffic. Commit 58235dbc begins at a first byte behind a rest of 10 bits, and wants 8 good bytes only if no rest comes in 255 tries. This table counts bytes lost after a name, as a middle and a most, in [run 53099254913](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53099254913) for senders which rest 0.3 s after 14 bytes and in [run 53122812671](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53122812671) for all others.

| baud | 14 bytes and a rest, 23d8ea45 | 58235dbc | random bytes without a rest, 23d8ea45 | 58235dbc | lines of text without a rest, 23d8ea45 | 58235dbc |
|---|---|---|---|---|---|---|
| 1,200 | 11, 16 | 0, 8 | 12, 16 | 38, 43 | 10, 22 | 32, 40 |
| 2,400 | 11, 15 | 0, 3 | 12, 14 | 38, 67 | 11, 17 | 34, 39 |
| 4,800 | 10, 15 | 0, 2 | 12, 17 | 34, 39 | 12, 18 | 36, 50 |
| 9,600 | 0, 0 | 0, 1 | 2, 16 | 23, 40 | 7, 21 | 18, 44 |
| 115,200 | 0, 0 | 0, 0 | 0, 8 | 7, 32 | 2, 17 | 16, 44 |
| 1,000,000 | 0, 0 | 0, 0 | 0, 0 | 0, 0 | 0, 23 | 20, 63 |

So a sender which rests gains, and one which never rests pays for this, since our chip spends 255 tries first. Most serial lines rest, so we kept this. All 336 names are right with each program and come at equal times. In 10 cases with text up to 6 wrong letters came before a first right one.

Each older set played again with 58235dbc, and since we knew all of these cases by then, none of these counts is a blind one.

| we played | cases | right, wrong, no name with a9a14c1 | with 58235dbc | middle time with a9a14c1 | with 58235dbc | runs |
|---|---|---|---|---|---|---|
| [recordings of real devices](#nine-protocols) | 320 | 234, 0, 86 | 234, 0, 86 | 1.86 ms | 1.85 ms | [52797928414](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52797928414) and [53122958359](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53122958359) |
| [recordings of other protocols](#other-traffic) | 147 | 0, 0, 147 | 0, 0, 147 |  |  | [52797928414](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52797928414) and [53122958359](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53122958359) |
| [recordings below our sample rate](#recordings-below-our-sample-rate) | 59 | 21, 1, 37 | 20, 1, 38 | 9.34 ms | 7.99 ms | [52797928414](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52797928414) and [53122958359](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53122958359) |
| [recordings of 81 strangers](#fresh-recordings) | 308 | 207, 1, 100 | 208, 1, 99 | 9.57 ms | 10.3 ms | [52889876675](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52889876675) and [53122961174](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53122961174) |
| other traffic of 52 strangers | 240 | 0, 3, 237 | 0, 3, 237 |  |  | [52889876675](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52889876675) and [53122961174](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53122961174) |
| recordings of 7 strangers below our sample rate | 18 | 12, 2, 4 | 13, 2, 3 | 170 ms | 113 ms | [52889876675](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52889876675) and [53122961174](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53122961174) |
| [an earlier blind test](#made-traffic) | 864 | 851, 0, 13 | 851, 0, 13 | 1.5 ms | 1.49 ms | [52830023474](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52830023474) and [53147407202](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53147407202) |
| [devices drawn by a public lottery](#larger-blind-test) | 8,640 | 8,541, 1, 98 | 8,535, 1, 104 | 1.38 ms | 1.38 ms | [52838832787](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52838832787) and [53147381645](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53147381645) |
| [devices drawn by a second public lottery](#second-public-lottery) | 10,560 | 10,282, 0, 278 | 10,275, 0, 285 | 1.77 ms | 1.76 ms | [52860180058](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52860180058) and [53147398695](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53147398695) |
| uarts with text or two fixed bits, from seeds of our first lottery | 1,920 | 1,759, 0, 161 | 1,763, 0, 157 | 4.17 ms | 4.16 ms | [52983827753](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52983827753) and [53147390079](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53147390079) |
| [traffic of our own tests](#traffic-of-our-own-tests) | 753 | 161, 7, 585 | 160, 8, 585 |  |  | [52908916077](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52908916077) and [53123005495](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53123005495) |

Over both lotteries 18 cases gain a name and 31 lose one, and we did not look for a cause of each.

Our generator now makes reads as well, which it calls `reads`, where a master looks for devices, sets registers and reads one to six bytes, with and without a stop before a read. With `--worn` memory of our chip holds random bits before each case, as after power on.

We practiced on seeds of our own, with random bits in memory. All 384 cases of `reads` get a right name in [run 53051684673](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53051684673), and of 1,152 cases with all twelve kinds of traffic 1,130 get a right name, 22 none and none a wrong one in [run 53054267098](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53054267098). Both counts belong to 23d8ea45. Commit 58235dbc gives 1,130 right names, 21 missing ones and 1 wrong one on 1,152 cases from other seeds, [run 53122803667](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53122803667). A uart at 1 Mbaud beside a wire with noise passes for i2c there, and on our C copy a9a14c1 and 23d8ea45 give this case a name of i2c too, while adecd80 names a uart.

### Third public lottery

Since our second lottery we changed our program, and our chip got a faster host port and shorter paths, so a third lottery draws cases nobody has played. We pushed these rules before this lottery drew a number, and we publish a first result, whatever comes out.

| Part | Fixed before |
|---|---|
| Chip | `src` at commit 7239c9c1 |
| Program | `programs/nine.s` at commit 58235dbc |
| Generator and judge | `signals` at commit 7239c9c1 |
| Lottery | [drand](https://drand.love) quicknet, round 35368012, due January 2, 2027, 16:30:00 UTC |
| Seeds | first eight hex digits of `randomness` in this round are a first seed, and 239 next ones follow |
| Cases | 11,520, which are 240 seeds for each of nine protocols, for two more kinds of uart as in our second lottery and for i2c with reads, from rest and in mid traffic, with still and with noisy free wires |
| Memory | random bits in all 512 data words before each case |

```
gh workflow run blind.yaml -f first=round35368012 -f count=240 -f kinds=uart,spi,i2c,usb,eth,jtag,swd,ps2,can,text,pairs,reads -f worn=yes
```

This round drew [b8474e38...](https://api.drand.sh/52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971/public/35368012), so 3091680824 is a first seed, and [run 53323815964](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53323815964) had started 9 minutes before.

| traffic | cases | right | no name | wrong | middle time from rest | middle time in mid traffic | longest time | every later word right | of these from a first word on |
|---|---|---|---|---|---|---|---|---|---|
| uart | 960 | 934 | 25 | 1 | 4 ms | 3.6 ms | 49.8 ms | 923 | 403 |
| spi | 960 | 930 | 30 | 0 | 2.52 ms | 2.08 ms | 48.6 ms | 823 | 111 |
| i2c | 960 | 938 | 22 | 0 | 1.49 ms | 2.27 ms | 47 ms | 933 | 421 |
| usb | 960 | 960 | 0 | 0 | 1.07 ms | 0.955 ms | 2.85 ms | 960 | 480 |
| ethernet | 960 | 960 | 0 | 0 | 0.714 ms | 0.52 ms | 19 ms | 955 | 293 |
| jtag | 960 | 960 | 0 | 0 | 0.702 ms | 0.283 ms | 14.5 ms | 960 | 436 |
| swd | 960 | 960 | 0 | 0 | 0.76 ms | 0.548 ms | 30.6 ms | 955 | 375 |
| ps2 | 960 | 957 | 3 | 0 | 6.48 ms | 6.4 ms | 43.4 ms | 957 | 478 |
| can | 960 | 958 | 1 | 1 | 1.81 ms | 2.39 ms | 36.6 ms | 958 | 474 |
| i2c, reads | 960 | 960 | 0 | 0 | 1.7 ms | 1.29 ms | 12 ms | 960 | 456 |
| uart, lines of text | 700 | 675 | 25 | 0 | 4.29 ms | 5.39 ms | 881 ms | 673 | 261 |
| uart, lines of text without rests | 260 | 254 | 6 | 0 | 3.61 ms | 6.27 ms | 872 ms | 254 | 81 |
| uart, bytes with two fixed bits | 648 | 620 | 28 | 0 | 4.08 ms | 3.92 ms | 1,671 ms | 613 | 229 |
| uart, bytes with two fixed bits, without rests | 312 | 206 | 106 | 0 | 2.37 ms | 4.13 ms | 1,564 ms | 204 | 110 |
| all | 11,520 | 11,272 | 246 | 2 | 1.74 ms | 1.74 ms | 1,671 ms | 11,128 | 4,608 |

| starts from | free wires | cases | right | no name | wrong |
|---|---|---|---|---|---|
| rest | still | 2,400 | 2,386 | 14 | 0 |
| rest | noise | 2,400 | 2,363 | 37 | 0 |
| rest | none | 960 | 948 | 12 | 0 |
| mid traffic | still | 2,400 | 2,334 | 66 | 0 |
| mid traffic | noise | 2,400 | 2,299 | 99 | 2 |
| mid traffic | none | 960 | 942 | 18 | 0 |

Two names are wrong, and both are i2c on free wires which change by chance. Beside a can bus at 250 kbit/s, seed 3091680886, our chip took two such free wires for i2c after 2.28 ms. An upside down uart at 1 Mbaud, seed 3091680856, passed for a clock of i2c after 0.53 ms, with a free wire as data. Practice had shown such a uart before we froze our program, as told in [round five](#round-five), and we had no repair for this.

Our nine protocols alone have 8,557 right names of 8,640, 81 missing ones and both wrong ones. Memory of our chip held random bits before each case.

Of all 246 missing names 106 belong to bytes with two fixed bits and no rest, which also fit upside down, and 136 have noise on free wires. Slow lines hold few bytes in 40 ms, so 23 of 30 spi cases without a name run at 100 kHz and 20 of 22 such i2c cases at 50 kHz.

144 right names came with a word nobody sent or with traffic which stopped, 101 of these on spi at 5 MHz and 5 on swd at 10 MHz for [reasons given above](#made-traffic).

If more such cases follow, right names lie between 97.5 and 98.2 percent, missing names between 1.8 and 2.5 percent and wrong names below 0.07 percent, each with 95 percent confidence.

## Traffic of our own tests

Tests of our library hold traffic of every other protocol we have a program for, so wires of each test go to uio0 to uio3 in a random order, again and again for 40 ms, and only our nine protocols should get a name.

| traffic of our tests | programs | cases | right, wrong, no name with f22b015 | programs | cases | right, wrong, no name with adecd80 |
|---|---|---|---|---|---|---|
| our nine protocols | 20 | 259 | 116, 0, 143 | 20 | 259 | 113, 0, 146 |
| protocols made of uart or spi frames | 8 | 34 | 1, 0, 33 | 8 | 34 | 1, 0, 33 |
| other protocols | 74 | 316 | 0, 7, 309 | 74 | 316 | 0, 2, 314 |

Wrong names by commit f22b015 are jtag for audio audio_controller/shape=2, i2c for displays tm1637/step=100, i2c for displays tm1637/step=40, jtag for probe jtag_chain/chips=4, jtag for probe jtag_port/seed=1, spi for tlc5620 tlc5620_target/period=1000/late=1, uart for xy2_100 xy2_100_receiver/khz=1000. Wrong names by commit adecd80 are i2c for displays tm1637/step=100, i2c for displays tm1637/step=40. Commit adecd80 leaves 146 cases of our nine protocols without a name, and 100 of these test each word length from 5 to 9 bits with each parity at 3 Mbaud, while nine.s names uarts of 8 bits at up to 1 Mbaud only.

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
| a frame or message which runs while our chip tells a name can come out wrong, as in 6 of 850 blind cases with a right name | program |
| four programs of our library hear less than listeners in signals/ do, because rc6_rx.s reads codes of 16 bits and wiegand_rx.s cards of 26 bits only, dcf77_rx.s loses a minute with a false pulse below 40 ms, and em4100_read.s missed all 192 tags in our first result | program |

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
python3 signals/made.py --long 1 --first 10000 --out blind.csv
python3 signals/made.py --long 1 --kinds text,pairs --out pairs.csv
python3 signals/slow.py --out slow.csv
python3 signals/others.py save 1/1 pads
python3 signals/others.py play 1/1 others.csv pads
python3 signals/lab.py dumps sigrok-test recordings
```

A last line cuts nine recordings to 14 ms or less for [our page](https://asic2027.netlify.app/lab.html), where a browser plays these to our chip. We chose nine which our chip reads right in every wire order, so our page shows good cases only, and tables above count all of them.

To hide devices nobody has played before, fork this repo, start workflow `blind` by hand under Actions and give a first seed of your own.

Each table comes from one of these files, which name every recording, wire order, answer and count of words.

| file | holds | run |
|---|---|---|
| [nine_first.csv](signals/nine_first.csv) | first round of nine.s, of which no answer changes later | [52253277600](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52253277600) |
| [nine_second.csv](signals/nine_second.csv) | second round of nine.s, which nobody changes later either | [52339958731](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52339958731) |
| [nine_third.csv](signals/nine_third.csv) | third round of nine.s | [52426526169](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52426526169) |
| [identify.csv](signals/identify.csv) | identify.s, which names uart, spi and i2c | [52249460446](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52249460446) |
| [known_first.csv](signals/known_first.csv) | first result of programs for a known protocol, with a run for each row | |
| [known.csv](signals/known.csv) | programs for a known protocol now, with a run for each row | |
| [damage.csv](signals/damage.csv) | damaged signals | [52422788980](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52422788980) |
| [blind.csv](signals/blind.csv) | made traffic from seeds 10000 to 10047, played once after we had finished nine.s of round three | [52426526116](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52426526116) |
| [blind_lottery.csv](signals/blind_lottery.csv) | made traffic from 480 seeds on, drawn by a public lottery after nine.s was final | [52438548801](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52438548801) |
| [lottery.csv](../board/lottery.csv) | same cases through our bridge for [a real board](board.md#hidden-devices-on-a-real-fpga), with nine pairs of delays of both real pins, by nine.s of round five | [53099252057](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53099252057) |
| [made.csv](signals/made.csv) | made traffic from seeds 9000 to 9047 by nine.s of round two | [52339958698](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52339958698) |
| [made_third.csv](signals/made_third.csv) | same cases by nine.s of round three | [52405404128](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52405404128) |
| [made_copy.csv](signals/made_copy.csv) | same cases by nine.s of round two on our C copy | |
| [others.csv](signals/others.csv) | traffic of our own tests by nine.s of round two | [52409451468](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52409451468) |
| [others_third.csv](signals/others_third.csv) | traffic of our own tests by nine.s of round three | [52405404128](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52405404128) |
| [fresh_played.csv](signals/fresh_played.csv) | recordings by strangers, played once by nine.s of round three | [52463446788](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52463446788) |
| [second_lottery.csv](signals/second_lottery.csv) | made traffic from seeds of a second public lottery, played once by nine.s of round four | [52860180058](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52860180058) |
| [third_lottery.csv](signals/third_lottery.csv) | made traffic from seeds of a third public lottery, played once by our final nine.s on our final source | [53323815964](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53323815964) |
| [nine_fourth.csv](signals/nine_fourth.csv) | fourth round of nine.s, commit a9a14c1 | [52797928414](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52797928414) |
| [fresh_again.csv](signals/fresh_again.csv) | these recordings by strangers again by nine.s of round four | [52889876675](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52889876675) |
| [blind_fourth.csv](signals/blind_fourth.csv) | cases of blind.csv by nine.s of round four | [52830023474](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52830023474) |
| [blind_lottery_fourth.csv](signals/blind_lottery_fourth.csv) | cases of blind_lottery.csv by nine.s of round four | [52838832787](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52838832787) |
| [pairs_third.csv](signals/pairs_third.csv) | uarts with lines of text or two fixed bits from seeds of this lottery, by nine.s of round three | [52552921483](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52552921483) |
| [pairs_fourth.csv](signals/pairs_fourth.csv) | same uarts by nine.s of round four | [52983827753](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52983827753) |
| [others_third_again.csv](signals/others_third_again.csv) | traffic of our own tests by nine.s of round three, on tests we have now, with 7 of 8 parts saved by run [52888336140](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52888336140) | [52908916077](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52908916077) |
| [others_fourth.csv](signals/others_fourth.csv) | same traffic by nine.s of round four | [52908916077](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52908916077) |
| [slow_third.csv](signals/slow_third.csv) | slow uarts and debug ports by nine.s of round three | [52830340781](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52830340781) |
| [slow_fourth.csv](signals/slow_fourth.csv) | same slow traffic by nine.s of round four | [52830340781](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52830340781) |
| [nine_fifth.csv](signals/nine_fifth.csv) | fifth round of nine.s, commit 58235dbc, which plays in all files below | [53122958359](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53122958359) |
| [fresh_fifth.csv](signals/fresh_fifth.csv) | recordings by strangers | [53122961174](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53122961174) |
| [blind_fifth.csv](signals/blind_fifth.csv) | cases of blind.csv | [53147407202](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53147407202) |
| [blind_lottery_fifth.csv](signals/blind_lottery_fifth.csv) | cases of blind_lottery.csv | [53147381645](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53147381645) |
| [second_lottery_fifth.csv](signals/second_lottery_fifth.csv) | cases of second_lottery.csv | [53147398695](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53147398695) |
| [pairs_fifth.csv](signals/pairs_fifth.csv) | cases of pairs_fourth.csv | [53147390079](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53147390079) |
| [others_fifth.csv](signals/others_fifth.csv) | traffic of our own tests | [53123005495](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53123005495) |
