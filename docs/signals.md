# Signals of real devices

Other people recorded these signals from real devices with logic analyzers, and we played each recording in simulation into pads of our Verilog, so no board took part. Our chip gets levels on uio0 to uio3 only, without a protocol, a wire order or a rate, and [programs/nine.s](../programs/nine.s) has to name one of nine protocols, each wire and a rate before a recording counts as right.

## Nine protocols

| traffic | devices | recordings | right | wrong | no name | hold enough | of these right |
|---|---|---|---|---|---|---|---|
| uart | 12 | 80 | 74 | 0 | 6 | 76 | 74 |
| uart at five rates added later | 5 | 28 | 0 | 0 | 28 | not counted |  |
| spi | 19 | 34 | 11 | 2 | 21 | 19 | 11 |
| i2c | 29 | 136 | 87 | 0 | 49 | 131 | 87 |
| usb | 3 | 11 | 11 | 0 | 0 | 11 | 11 |
| jtag | 2 | 12 | 3 | 0 | 9 | 5 | 3 |
| swd | 1 | 3 | 3 | 0 | 0 | 3 | 3 |
| ps2 | 1 | 2 | 2 | 0 | 0 | 2 | 2 |
| can | 2 | 14 | 4 | 0 | 10 | 6 | 4 |
| all | 74 | 320 | 195 | 2 | 123 | 253 | 195 |

These numbers belong to nine.s of commit 9415d6e, which was finished before nine.s had played any recording, and nobody changes this table later. 28 uarts run at a rate which nine.s had no round for at first, and these count here as well. Both last columns leave out recordings which hold less than [protocols.md](protocols.md#names-of-unknown-wires) lists for a name, such as one frame, one byte or a call which no device answers. A script of ours counts this with sigrok decoders, so this second count uses a rule of our own.

No recording of 10 Mbit ethernet exists in this collection, so this name has made traffic only. [SigNet-10](https://data.mendeley.com/datasets/vcbmwf7s4w/1) and [a smaller set](https://data.mendeley.com/datasets/x8x39r6nmt/1) hold 20,337 real frames from an oscilloscope in 3.55 GB, but a bot check on this site stops programs, so a person has to fetch these files first.

| traffic | right names | middle time to a name | every word right | words sent | missing | wrong words | extra |
|---|---|---|---|---|---|---|---|
| uart | 74 | 1.44 ms | 72 | 14,765 | 107 | 0 | 1 |
| spi | 11 | 15.3 ms | 7 | 13,022 | 5,733 | 161 | 54 |
| i2c | 87 | 29.4 ms | 49 | 220,717 | 19,413 | 185 | 0 |
| usb | 11 | 7.05 ms | 10 | 3,243 | 1,174 | 0 | 0 |
| jtag | 3 | 204 ms | 3 | 12 | 0 | 0 | 0 |
| swd | 3 | 0.327 ms | 2 | 4,506 | 104 | 0 | 0 |
| ps2 | 2 | 266 ms | 2 | 34 | 0 | 0 | 0 |
| can | 4 | 86.2 ms | 1 | 1,607 | 566 | 0 | 0 |

Our older [programs/identify.s](../programs/identify.s) names only uart, spi and i2c and has no check against other traffic. Of 250 recordings of these three 179 got a right name and 37 a wrong one, and 89 of 232 other recordings got a wrong name as well, so nine.s took over.

## Other traffic

Each of these speaks another protocol, or breaks a rule which every name of ours needs, so no name is a good end and a wrong name is a bad one.

| traffic | recordings | no name | a wrong name | a right name |
|---|---|---|---|---|
| other protocols | 147 | 146 | 1 | 0 |
| spi without a low select | 2 | 2 | 0 | 0 |
| uart at another rate or word length | 7 | 3 | 0 | 4 |
| usb full speed | 6 | 6 | 0 | 0 |

## Recordings below our sample rate

These were sampled too slowly for our rule, so no row above counts these, but we played each one as well.

| traffic | devices | recordings | right | wrong | no name |
|---|---|---|---|---|---|
| spi | 5 | 13 | 6 | 2 | 5 |
| i2c | 3 | 5 | 1 | 2 | 2 |
| usb | 1 | 4 | 3 | 0 | 1 |
| jtag | 3 | 6 | 0 | 0 | 6 |
| swd | 2 | 24 | 1 | 1 | 22 |
| can | 1 | 1 | 0 | 0 | 1 |
| spi without a low select | 1 | 1 | 0 | 0 | 1 |
| uart at another rate or word length | 3 | 4 | 0 | 0 | 4 |
| usb full speed | 1 | 1 | 0 | 0 | 1 |
| all | 20 | 59 | 11 | 5 | 43 |

## Why a right name is missing

| cause | recordings | traffic | what would give a name |
|---|---|---|---|
| a protocol outside our list | 146 | 146 other protocols | nothing, since no name is right |
| a rate outside our list | 28 | 28 uart at five rates added later | a longer list of rates |
| a word of 7 or 9 bits | 3 | 3 uart at another rate or word length | a round for each word length |
| a can fd frame | 8 | 8 can | a reader for this format |
| a first can frame with an id of 29 bits | 2 | 2 can | a reader for long ids |
| no select wire goes low | 5 | 3 spi, 2 spi without a low select | a round without a select wire |
| select rises with a last clock edge | 2 | 2 spi | a look at a clock after select rose |
| a rate of 12 Mbit/s | 6 | 6 usb full speed | a program for full speed only |
| a false name came first | 3 | 2 spi, 1 other protocols | stricter checks in a round |
| too few frames or messages | 36 | 27 i2c, 9 spi | a lower need, but then false names come first more often |
| too few bytes with a lone bit | 4 | 4 uart | a lower need, but then false names come first more often |
| no id read after a reset | 7 | 7 jtag | a name without an id, but then other clocked traffic passes |
| first 7 bits all equal | 1 | 1 spi | a look at more bits of a frame |
| no device answers | 1 | 1 i2c | a name without an answer, but then other clocked traffic passes |
| an address below 8 | 3 | 3 i2c | a name for a reserved address |
| good ones over 511 changes apart | 19 | 16 i2c, 3 spi | a lower need, or a longer tape on a chip |
| good ones over 100 ms apart | 1 | 1 spi | longer rounds |
| over 511 changes before a right round | 8 | 2 uart, 2 i2c, 2 jtag, 2 spi | a longer tape on a chip, or more rounds side by side |
| sampled too slowly for our rule | 59 |  | nothing, a poor recording |
| sigrok finds nothing or complains | 8 |  | nothing, a poor recording |
| no sample rate | 6 |  | nothing, a poor recording |
| made by software | 35 |  | nothing, no real device |
| no edge | 1 |  | nothing, an empty recording |
| more than four wires | 10 |  | nothing, our tape hears four wires |

| ids of a can recording | recordings | right | wrong | no name |
|---|---|---|---|---|
| 11 bits | 1 | 1 | 0 | 0 |
| 29 bits | 1 | 0 | 0 | 1 |
| 11 and 29 bits | 4 | 3 | 0 | 1 |
| can fd | 8 | 0 | 0 | 8 |

## Wrong names

| recording | protocol | wrong name | after | cause |
|---|---|---|---|---|
| spi/adf4351/set-4000mhz | spi | can data1 500000 | 0.897 ms | a steady clock, 10.8 us low and 3.2 us high, reads as a can frame of zeros whose checksum is 0 too |
| spi/mx25l1605d/mx25l1605d_write | spi | i2c sda1 scl3 | 26.4 ms | sampled too slowly for our rule, so data seems to move at odd times |
| swd/stlink_openocd/wait_retry | swd | i2c sda3 scl2 | 4.81 ms | sampled too slowly for our rule, so data seems to move at odd times |
| sdcard/spi_mode/xmore_512mb/xmore_512mb_read_3blocks_A | spi | uart data2 1000000 turned | 39 ms | a clock of 1 MHz gives bits of 1 us, and blocks read from a memory card hold 16 good bytes in a row for such a uart |
| i2c/eeprom_24xx/onsemi_cat24c256/glasgow-firmware-flash | i2c | uart data1 1000000 turned | 3 ms | sampled too slowly for our rule, so data seems to move at odd times |
| spi/spiflash/winbond_w25q80d/chip_erase_and_writes | spi | uart data1 921600 turned | 6.96 ms | sampled too slowly for our rule, so data seems to move at odd times |
| avr_pdi/atxmega128a1/atxmega128a1-pdi-flash-write-blinky | avr_pdi | uart data0 1000000 turned | 74.9 ms | pdi sends frames of a uart beside a clock of 1 MHz, and these fit an inverted one too |
| i2c/eeprom_24xx/onsemi_cat24c256/glasgow-firmware-flash_snippet | i2c | uart data3 1000000 turned | 4.12 ms | sampled too slowly for our rule, so data seems to move at odd times |

## Programs for a known protocol

Here a program for one protocol gets its wires and rate, and a recording is complete once our chip outputs every message a sigrok decoder reads from this recording.

| protocol | devices | recordings | complete at first | complete now | messages by sigrok | missing | wrong | extra |
|---|---|---|---|---|---|---|---|---|
| [i2c](../signals/i2c_tap.s) | 30 | 141 | 129 | 135 | 288,930 | 284 | 0 | 0 |
| [uart](../programs/uart_any_rx.s) | 22 | 122 | 121 | 121 | 34,391 | 5,277 | 2,260 | 2,118 |
| [spi](../signals/spi_tap.s) | 27 | 50 | 33 | 44 | 871,956 | 211,109 | 12,796 | 3,662 |
| [swd](../signals/swd_tap.s) | 3 | 28 | 27 | 27 | 119,738 | 51 | 1 | 1 |
| [jtag](../signals/jtag_tap.s) | 4 | 18 | 15 | 15 | 4,912 | 699 | 47 | 0 |
| [em4100 tag](../programs/em4100_read.s) | 4 | 16 | 0 | 14 | 192 | 2 | 0 | 3 |
| [am230x sensor](../signals/dht_tap.s) | 7 | 15 | 15 | 15 | 130 | 0 | 0 | 5 |
| [caliper](../programs/caliper_rx.s) | 1 | 14 | 14 | 14 | 194 | 0 | 0 | 0 |
| [usb low speed](../signals/usb_tap.s) | 3 | 14 | 13 | 13 | 5,121 | 192 | 79 | 927 |
| [1-wire](../signals/onewire_tap.s) | 5 | 12 | 11 | 11 | 31,208 | 193 | 3 | 251 |
| [usb power delivery](../signals/pd_tap.s) | 4 | 9 | 8 | 8 | 479 | 2 | 0 | 0 |
| [nec remote](../programs/nec_rx.s) | 2 | 8 | 8 | 8 | 112 | 0 | 0 | 0 |
| [ws2812 leds](../programs/ws2812_rx.s) | 3 | 8 | 7 | 7 | 965,597 | 0 | 4 | 0 |
| [can](../programs/can.s) | 2 | 7 | 6 | 6 | 2,989 | 714 | 7 | 0 |
| [mdio](../signals/mdio_tap.s) | 3 | 6 | 6 | 6 | 384 | 0 | 0 | 0 |
| [hdmi cec](../signals/cec_tap.s) | 1 | 5 | 5 | 5 | 450 | 0 | 0 | 0 |
| [rc5 remote](../programs/rc5_rx.s) | 1 | 4 | 0 | 4 | 55 | 0 | 0 | 0 |
| [rc6 remote](../signals/rc6_tap.s) | 2 | 3 | 2 | 3 | 74 | 0 | 0 | 0 |
| [sirc remote](../programs/sirc_rx.s) | 1 | 2 | 2 | 2 | 6 | 0 | 0 | 0 |
| [ps/2](../programs/ps2_host.s) | 1 | 2 | 2 | 2 | 34 | 0 | 0 | 0 |
| [qi](../programs/qi_charger.s) | 2 | 2 | 2 | 2 | 136 | 0 | 0 | 0 |
| [dsi](../programs/dsi_gear.s) | 1 | 1 | 1 | 1 | 39 | 0 | 0 | 0 |
| [wiegand](../signals/wiegand_tap.s) | 1 | 1 | 0 | 1 | 2 | 0 | 0 | 0 |
| all | 130 | 488 | 427 | 464 | 2,327,129 | 218,523 | 15,197 | 6,967 |

Our programs output every message in 464 of 488 recordings of 130 devices, and 218,523 of 2,327,129 messages are missing and 15,197 are wrong. Another 37 recordings were not complete at first, because of faults in our own listeners, which we repaired after this first result. Left out are 35 made by software, 17 of can fd and faster usb, which no program of ours speaks, 5 in which sigrok finds nothing, 4 without a sample rate.

| why words are missing or wrong | fault of | recordings |
|---|---|---|
| sampled too slowly for our rule | recording | 3 jtag, 3 spi, 1 can, 1 uart, 1 usb low speed |
| a stop comes within a last clock, so a last byte is lost | program | 6 i2c |
| no phase is known yet in a first tag | program | 2 em4100 tag |
| cause not found yet | open | 1 ws2812 leds, 1 usb power delivery |
| a command turns this bus to overdrive speed | program | 1 1-wire |
| a clock of 25 MHz, while our chip reads spi up to 20 MHz | chip | 1 spi |
| one byte in each word, and bytes come faster than a host reads words | program | 1 spi |
| a clock of 50 MHz, while our chip reads spi up to 20 MHz | chip | 1 spi |
| a host turns overrun detection on, so data follows a wait too | program | 1 swd |

Chameleon [publishes](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/a20d1d2931cbd54cdab3b4ef4365dbd291ae78cf/docs/recordings.md) such a count for programs of a chip in simulation, and a table below holds only recordings both teams played. Chameleon plays 250 ms of a uart and shortens silences, and answers as a device on i2c and spi, while we play 2 to 6 s of each recording as it is and only listen. Two exceptions are dcf77, which both teams play 1,000 times faster, and remotes, where we add 10 ms of silence since some recordings start inside a first pulse.

| their name | recordings of both | complete at first by ours | complete now by ours | complete by theirs |
|---|---|---|---|---|
| cec | 5 | 5 | 5 | 5 |
| usb power delivery | 9 | 8 | 8 | 7 |
| qi | 2 | 2 | 2 | 2 |
| can | 7 | 6 | 6 | 6 |
| dmx512 | 10 | 10 | 10 | 10 |
| dsi | 1 | 1 | 1 | 1 |
| em4100 | 16 | 0 | 14 | 16 |
| wiegand | 1 | 0 | 1 | 1 |
| ir nec | 8 | 8 | 8 | 8 |
| ir rc5 | 4 | 0 | 4 | 4 |
| ir rc6 | 3 | 2 | 3 | 3 |
| ir sirc | 2 | 2 | 2 | 1 |
| am230x | 13 | 13 | 13 | 13 |
| uart | 81 | 81 | 81 | 78 |
| usb ls | 9 | 9 | 9 | 5 |
| caliper | 14 | 14 | 14 | 14 |
| i2c target | 102 | 95 | 98 | 92 |
| mdio | 3 | 3 | 3 | 3 |
| spi target | 2 | 2 | 2 | 2 |
| all | 292 | 261 | 284 | 271 |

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
| [nine_first.csv](signals/nine_first.csv) | first result of nine.s, of which no answer changes later | [52253277600](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52253277600) |
| [identify.csv](signals/identify.csv) | identify.s, which names uart, spi and i2c | [52249460446](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52249460446) |
| [known_first.csv](signals/known_first.csv) | first result of programs for a known protocol, with a run for each row | |
| [known.csv](signals/known.csv) | programs for a known protocol now | [52298077564](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52298077564) |
