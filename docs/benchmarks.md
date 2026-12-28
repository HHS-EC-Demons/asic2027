# Benchmarks

Every number of our chip links to a run on GitHub, where our Verilog ran in simulation or our layout was made, and every number of another team links to its own page at one fixed commit. No number of ours comes from a board, while many numbers of others do, so column ran on tells where a number of others comes from.

<!-- best -->
Ours is ahead in 10 benchmarks, another design is ahead in 12 and 4 are level.

| benchmark | ours | best of others | design | ran on | ahead |
| --- | --- | --- | --- | --- | --- |
| uart send | [20 Mbaud](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), 15 bytes with no gap read by receivers 2% off | [7.5 Mbaud](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/rates.md), fastest setting whose test passes | Chameleon | simulation | ours |
| uart receive | [8.57 Mbaud](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), 14 bytes with no gap from a sender at same rate | [3.75 Mbaud](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/rates.md), fastest setting whose test passes | Chameleon | simulation | ours |
| uart on one clock | not measured | [30 Mbaud](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/rates.md), one chip talks to itself on one clock | Chameleon | simulation |  |
| spi controller | [30 MHz](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), bytes both ways in four modes by two threads | [25 MHz](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md), fastest in simulation | Four harts | simulation | ours |
| spi target | [18 MHz](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), answers fast read of a flash | [5.9 MHz](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md), fastest in simulation | Four harts | simulation | ours |
| dual spi | [60 Mbit/s](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), reads a flash on two wires | none published |  |  |  |
| quad spi | [30 Mbit/s](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), reads and writes a flash on four wires | [60 Mbit/s](https://github.com/kdp1965/ihp-um-janestreet-prism/blob/68813dc522ed5ebc8d444b954d896bddd7d337a5/README.md), four wires at 15 MHz with a flash chip | PRISM | FPGA | theirs |
| i2c controller | [2.4 MHz](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), a memory answers and no byte is wrong | [1.67 MHz](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/rates.md), fastest setting whose test passes | Chameleon | simulation | ours |
| i2c by its standard | not measured | [0.625 MHz](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/tools/chameleon/speed/table.md), fastest which keeps every time of its standard | Chameleon | simulation |  |
| i2c target | [1.2 MHz](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), answers as a memory of 256 bytes | [0.833 MHz](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/rates.md), safe at every phase of its clock | Chameleon | simulation | ours |
| can | [1.25 Mbit/s](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), hears frames of senders 0.5% off | [1 Mbit/s](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/rates.md), fastest setting whose test passes | Chameleon | simulation | ours |
| usb | [12 Mbit/s](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), a keyboard at full speed answers its host | [12 Mbit/s](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/docs/results.md), host and device on two engines | Vernier 64 | FPGA | same |
| ethernet | [10 Mbit/s](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), sends frames of 14 to 256 bytes | [10 Mbit/s](https://github.com/parthDOOM/escapement/blob/e16189eda4dc987ab72d5406f293320d560e6330/README.md), sent 20 of 20 frames and received 25 of 25 | Escapement | FPGA | same |
| jtag host | [6.67 MHz](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), scans of two devices, tck low longer than high | [10 MHz](https://github.com/kdp1965/ihp-um-janestreet-prism/blob/68813dc522ed5ebc8d444b954d896bddd7d337a5/README.md), read a Zynq chip | PRISM | FPGA | theirs |
| jtag target | [1.25 MHz](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), scans of a chain | [1.14 MHz](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md), 60056 scans by a debug probe with none wrong | Four harts | FPGA | ours |
| swd host | [5.45 MHz](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), reads and writes of a port, a pause may stretch its clock | [8.3 MHz](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md), highest rate in simulation | Cleo | simulation | theirs |
| swd target | [4 MHz](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), reads and writes by a probe | [1.2 MHz](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md), fastest in simulation | Four harts | simulation | ours |
| host link | [10 Mbit/s](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), random words written then read back | [199.9 Mbit/s](https://github.com/josusanmartin/wirelingo/blob/1979e4cb94c25347b3cf7331208c77603f3f3281/docs/info.md), bursts of 4096 words on four wires | Wirelingo | simulation | theirs |
| answer | [33.4 to 50.0 ns](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), armed before an edge comes beside 13 busy threads | [70 to 90 ns](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md), 3 to 4 clocks from an input edge to an output edge | Cleo | simulation | ours |
| aimed answer | not measured | [20 ns](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md), a reply aimed ahead of a clock edge | Four harts | FPGA |  |
| output step | [16.7 ns](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), least change of a pulse | [0.23 ns](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/README.md), typical corner of its layout | Vernier 256 | layout | theirs |
| input step | [16.6 ns](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), spread of measured times of an edge | [0.4 ns](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/README.md), step of an edge time | Vernier 64 | layout | theirs |
| reload | [0 edges](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52246498460), 20 reloads beside two waves and a uart, edges moved | [0 clocks](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/README.md), no edge of a sound moved during five reloads | Lyrebird | layout | same |
| reload time | not measured | none published |  |  |  |
| programs at once | [14](../src/top.v), threads on one shared pipeline | [16](https://github.com/membaye/moiraitest/blob/2c566a866dd92d2035681e923d59c70a3a215380/README.md), threads on one shared pipeline | Moirai |  | theirs |
| programs | [152](../programs), programs | [330](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md), programs | Loom |  | theirs |
| middle program | [46 instructions](../programs), median of all programs | [45 instructions](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/docs/results.md), half of its programs for unfamiliar protocols hold no more | Vernier 64 |  |  |
| largest program | [438 instructions](../programs), room is 512 | [177 instructions](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/docs/results.md), for an unfamiliar protocol | Vernier 64 |  |  |
| program memory | [512 instructions](../programs), shared by 14 threads | [2048 instructions](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md), two cores of 1024 | Four harts |  |  |
| first run | [13 of 33](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52057428225), unfamiliar protocols before any test had run | [24 of 24](https://github.com/MarcosAsh/protocol-emulator/blob/c78e5417ae3473abd44fbd64c5d9238e17cc6516/README.md), invented exchanges | protocol-emulator | FPGA | theirs |
| last run | [33 of 33](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52068053287), unfamiliar protocols after repairs | [48 of 48](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/README.md), 16 known and 32 invented | Lyrebird | simulation | same |
| naming | not measured | [400 of 400](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md), random line codes named by a PC | Tessera | simulation |  |
| recordings | not measured | [373 of 407](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/recordings.md), knows which protocol and hears all that sigrok hears | Chameleon | simulation |  |
| faults | not measured | [3229 of 3474](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/README.md), 245 change nothing | Lyrebird | simulation |  |
| clock | [61.8 MHz](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52062377432), slow corner and 93.1 typical | [62.5 MHz](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md), slow corner | Tessera | layout | theirs |
| cells | [37581](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52062377432), standard cells | [32312](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/README.md), standard cells | Vernier 64 | layout | theirs |
| power | [48.5 mW](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52062377432), every net at an assumed activity at 60 MHz | [4.36 mW](https://github.com/parthDOOM/escapement/blob/e16189eda4dc987ab72d5406f293320d560e6330/docs/00-WRITEUP.md), sends a UART at 50 MHz | Escapement | layout | theirs |
<!-- end best -->

A higher number is better for rates, counts, shares and clock, and a lower number is better for times, steps, edges moved, cells and power. Program size and program memory have no better end, since instructions of two designs do different amounts of work.

## Where we are behind

| benchmark | why |
|---|---|
| host link | one wire each way at a sixth of our clock, while Wirelingo moves four wires on each of its clocks |
| output step, input step | an edge of ours sits on a grid of one clock, while these designs delay an edge inside one clock with a row of gates |
| programs at once | Moirai has 16 threads, and 16 of ours found no room for wires on our tiles |
| programs | Loom counts more small programs |
| first run | 20 of 33 had a mistake in a program or in a test of ours, and all passed after 1 to 3 runs |
| recordings | Chameleon knows which protocol a recording holds, while ours first has to find protocol, wires and rate |
| clock | our layout aims at 60 MHz and has 0.5 ns left at its slowest corner |
| cells | 14 threads need more room than two engines |
| power | a clock feeds all 14 threads at all times, so 8.17 of 8.22 mW flow with nothing to do |

## Power

| load | clock | power |
|---|---|---|
| no thread runs | 50 MHz | 8.17 mW |
| one thread sends a uart at 115200 baud | 50 MHz | 8.22 mW |
| one thread sends a uart at 115200 baud | 60 MHz | 9.86 mW |
| 14 threads compute with no pause | 60 MHz | 16.36 mW |
| activity assumed on every net | 60 MHz | 48.5 mW |

[Run 52253765321](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52253765321) simulates gates of our [layout 52062377432](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52062377432) for 200 us of each load and adds up what every net does at a typical corner, but a last line comes from a layout report, whose tools assume how often a net changes. Power of two designs is hard to compare for this reason, because a report like ours gives 48.5 mW where Escapement counts 4.36 mW for one uart at 50 MHz. Our line for one uart at 50 MHz is counted as Escapement counts, so this line stands in our first table.

## How ours is counted

An outside model of each other end checks every bit, and a setting counts once all tries at that setting and at every slower one pass. Pads of a real chip add time both ways, so clocked buses were also run with 10 ns more in each pad.

<!-- measured -->
| benchmark | counted as | ours | with 10 ns more in each pad | first setting which fails |
| --- | --- | --- | --- | --- |
| uart send | 15 bytes with no gap read by receivers 2% off | 20 Mbaud |  | 30 Mbaud, wrong bytes |
| uart receive | 14 bytes with no gap from senders 3% off | 7.5 Mbaud |  | 8.57 Mbaud, wrong bytes |
| uart receive | 14 bytes with no gap from a sender at same rate | 8.57 Mbaud |  | 10 Mbaud, wrong bytes |
| spi controller | bytes both ways in four modes | 10 MHz | 7.5 MHz | 15 MHz, wrong bytes read |
| spi controller | bytes both ways in four modes by two threads | 30 MHz | 30 MHz |  |
| spi controller | words sent to a display | 30 MHz |  |  |
| spi target | answers read id of a flash | 11 MHz | 9 MHz | 12 MHz, miso moved within 3 ns before a rising edge |
| spi target | answers read of a flash | 6 MHz | 6 MHz | 6.5 MHz, miso is not driven |
| spi target | answers fast read of a flash | 18 MHz | 13 MHz | 19 MHz, miso moved within 3 ns before a rising edge |
| dual spi | reads a flash on two wires | 60 Mbit/s |  |  |
| quad spi | reads and writes a flash on four wires | 30 Mbit/s |  | 60 Mbit/s, an outside part saw a broken rule |
| i2c controller | keeps every time of a standard for 1 MHz | 1 MHz |  | 1.67 MHz, scl is too fast |
| i2c controller | a memory answers and no byte is wrong | 2.4 MHz |  | 6 MHz, no answer |
| i2c target | answers as a memory of 256 bytes | 1.2 MHz |  | 1.4 MHz, an outside part saw a broken rule |
| can | hears frames of senders 0.5% off | 1.25 Mbit/s |  | 2 Mbit/s, no answer |
| usb | a keyboard at low speed answers its host | 1.5 Mbit/s |  |  |
| usb | a keyboard at full speed answers its host | 12 Mbit/s |  |  |
| ethernet | sends frames of 14 to 256 bytes | 10 Mbit/s |  |  |
| ethernet | hears frames of 60 to 508 bytes with 7 ns of jitter | 10 Mbit/s |  |  |
| jtag host | scans of two devices, tck low longer than high | 6.67 MHz | none | 7.5 MHz, wrong ids |
| jtag host | scans of two devices | 3.75 MHz | 3.75 MHz | 4.29 MHz, wrong answer |
| jtag target | scans of a chain | 1.25 MHz | 1.25 MHz | 1.5 MHz, wrong answer |
| swd host | reads and writes of a port, a pause may stretch its clock | 5.45 MHz | 5.45 MHz | 6.67 MHz, wrong word |
| swd host | reads and writes of a port | 3.53 MHz | 3.53 MHz | 3.75 MHz, wrong answer |
| swd target | reads and writes by a probe | 4 MHz | 4 MHz | 5 MHz, wrong answer |
| host link | random words written then read back | 10 Mbit/s |  | 12 Mbit/s, wrong words |
| answer | armed before an edge comes beside 13 busy threads | 33.4 to 50.0 ns |  |  |
| answer | armed before an edge comes | 33.4 to 50.0 ns |  |  |
| answer | picked by a branch after an edge beside 13 busy threads | 350.0 to 566.4 ns |  |  |
| answer | picked by a branch after an edge | 166.7 to 183.3 ns |  |  |
| output step | least change of a pulse | 16.7 ns |  |  |
| input step | spread of measured times of an edge | 16.6 ns |  |  |
| reload | 20 reloads beside two waves and a uart, edges moved | 0 edges |  |  |
<!-- end measured -->

## Known parts

These numbers come from makers and from authors of open programs, so none was measured by us.

<!-- parts -->
| benchmark | part | number | counted as | source |
| --- | --- | --- | --- | --- |
| uart send | RP2040 PIO | [15.6 Mbaud](https://raw.githubusercontent.com/raspberrypi/pico-examples/0d62f75bafc2c8120d3276c3343d1a9195e909e9/pio/uart_tx/uart_tx.pio) | 8 clocks a bit at 125 MHz | maker |
| uart receive | RP2040 PIO | [15.6 Mbaud](https://raw.githubusercontent.com/raspberrypi/pico-examples/0d62f75bafc2c8120d3276c3343d1a9195e909e9/pio/uart_rx/uart_rx.pio) | 8 clocks a bit at 125 MHz | maker |
| spi controller | RP2040 PIO | [31.3 MHz](https://raw.githubusercontent.com/raspberrypi/pico-examples/0d62f75bafc2c8120d3276c3343d1a9195e909e9/pio/spi/spi.pio) | 4 clocks a bit both ways at 125 MHz | maker |
| spi controller | RP2040 PIO | [62.5 MHz](https://raw.githubusercontent.com/raspberrypi/pico-examples/0d62f75bafc2c8120d3276c3343d1a9195e909e9/pio/st7789_lcd/st7789_lcd.pio) | sends only at 125 MHz | maker |
| spi target | RP2040 PIO | [20.8 MHz](https://raw.githubusercontent.com/raspberrypi/pico-examples/0d62f75bafc2c8120d3276c3343d1a9195e909e9/pio/clocked_input/clocked_input.pio) | hears only and at a sixth of 125 MHz | maker |
| can | RP2040 PIO | [1 Mbit/s](https://raw.githubusercontent.com/KevinOConnor/can2040/2988d4f11d8bff93f5a3d317fcd5e384a6aa3481/README.md) | can2040 with help of a core | board |
| usb | RP2040 PIO | [12 Mbit/s](https://raw.githubusercontent.com/sekigon-gonnoc/Pico-PIO-USB/619cbf2d22bb07fe57a8c728c0a3d17b055db9d3/README.md) | host and device with help of a core | board |
| ethernet | RP2040 PIO | [10 Mbit/s](https://raw.githubusercontent.com/kingyoPiyo/Pico-10BASE-T/a7f78cb5d0cadcb2906ba64bebf5fbc7b1799d47/README.md) | sends only | board |
| programs at once | RP2040 PIO | [8](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf) | two blocks of four state machines | data sheet |
| programs at once | RP2350 PIO | [12](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf) | three blocks of four state machines | data sheet |
| programs at once | AM335x PRU | [2](https://www.ti.com/lit/ds/symlink/am3358.pdf) | cores | data sheet |
| program memory | RP2040 PIO | [64 instructions](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf) | two blocks of 32 | data sheet |
| clock | RP2040 PIO | [133 MHz](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf) | both cores and PIO | data sheet |
| program memory | RP2350 PIO | [96 instructions](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf) | three blocks of 32 | data sheet |
| clock | RP2350 PIO | [150 MHz](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf) | both cores and PIO | data sheet |
| program memory | AM335x PRU | [4096 instructions](https://www.ti.com/lit/ds/symlink/am3358.pdf) | two cores with 8 KB each | data sheet |
| clock | AM335x PRU | [200 MHz](https://www.ti.com/lit/ds/symlink/am3358.pdf) | one instruction a clock | data sheet |
| spi controller | FlexIO | [30 MHz](https://www.nxp.com/docs/en/application-note/AN14527.pdf) | a quarter of its clock of 120 MHz | application note |
<!-- end parts -->

## Every published number

<!-- field -->
| benchmark | design | number | counted as | ran on |
| --- | --- | --- | --- | --- |
| uart send | Vernier 256 | [3 Mbaud](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/docs/protocols.md) | highest rate listed for both ends | simulation |
| uart send | PRISM | [3 Mbaud](https://github.com/kdp1965/ihp-um-janestreet-prism/blob/68813dc522ed5ebc8d444b954d896bddd7d337a5/README.md) | echo with a USB serial adapter and no error | FPGA |
| uart send | Tessera | [3 Mbaud](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md) | highest of three rates tested | simulation |
| uart send | Loom | [1.5625 Mbaud](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md) | rate of its test | simulation |
| uart send | Resolve Research | [0.2304 Mbaud](https://github.com/mrnathanhumphrey-droid/protocol-emulator-asic/blob/d7af8940d117d7e0c6d1ad11bbe7a7b267109826/README.md) | highest rate on its bench | FPGA |
| uart send | Chameleon | [7.5 Mbaud](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/rates.md) | fastest setting whose test passes | simulation |
| uart send | Cleo | [4.5 Mbaud](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | highest rate in simulation | simulation |
| uart send | Four harts | [3.125 Mbaud](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | 18.4 million characters with none wrong | FPGA |
| uart receive | Vernier 256 | [3 Mbaud](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/docs/protocols.md) | with senders 3% off | simulation |
| uart receive | PRISM | [3 Mbaud](https://github.com/kdp1965/ihp-um-janestreet-prism/blob/68813dc522ed5ebc8d444b954d896bddd7d337a5/README.md) | echo with a USB serial adapter and no error | FPGA |
| uart receive | Loom | [0.781 Mbaud](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md) | rate of its test | simulation |
| uart receive | Chameleon | [3.75 Mbaud](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/rates.md) | fastest setting whose test passes | simulation |
| uart receive | Cleo | [3.3 Mbaud](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | highest rate in simulation | simulation |
| uart receive | Four harts | [3.125 Mbaud](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | characters from a microcontroller | FPGA |
| uart receive | Lyrebird | [3 Mbaud](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/docs/protocols.md) | with senders 2.5% off | simulation |
| uart on one clock | Chameleon | [30 Mbaud](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/rates.md) | one chip talks to itself on one clock | simulation |
| spi controller | Vernier 256 | [15 MHz](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/docs/protocols.md) | four modes | simulation |
| spi controller | Vernier 256 | [10 MHz](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/fpga/README.md) | writes to an audio codec | FPGA |
| spi controller | Vernier 64 | [10 MHz](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/README.md) | with a motion sensor | FPGA |
| spi controller | PRISM | [15 MHz](https://github.com/kdp1965/ihp-um-janestreet-prism/blob/68813dc522ed5ebc8d444b954d896bddd7d337a5/README.md) | 739 frames with a flash chip and no error | FPGA |
| spi controller | Tessera | [3.75 MHz](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md) | all four modes | simulation |
| spi controller | Loom | [0.781 MHz](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md) | all four modes | simulation |
| spi controller | Moirai | [2.5 MHz](https://github.com/membaye/moiraitest/blob/2c566a866dd92d2035681e923d59c70a3a215380/README.md) | rate of its test | simulation |
| spi controller | Chameleon | [5 MHz](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/rates.md) | fastest setting whose test passes | simulation |
| spi controller | Cleo | [6.25 MHz](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | highest rate in simulation | simulation |
| spi controller | Four harts | [25 MHz](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | fastest in simulation | simulation |
| spi controller | Lyrebird | [10 MHz](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/docs/protocols.md) | fastest at a divider of 2 | simulation |
| spi target | Vernier 256 | [0.4 MHz](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/docs/protocols.md) | answers as a flash chip | simulation |
| spi target | Escapement | [0.416 MHz](https://github.com/parthDOOM/escapement/blob/e16189eda4dc987ab72d5406f293320d560e6330/README.md) | proved bound for a flash read | proof |
| spi target | PRISM | [4 MHz](https://github.com/kdp1965/ihp-um-janestreet-prism/blob/68813dc522ed5ebc8d444b954d896bddd7d337a5/README.md) | echo with a microcontroller and no error | FPGA |
| spi target | Tessera | [1.25 MHz](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md) | answers as a flash chip | simulation |
| spi target | Loom | [0.39 MHz](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md) | all four modes | simulation |
| spi target | Moirai | [1.9 MHz](https://github.com/membaye/moiraitest/blob/2c566a866dd92d2035681e923d59c70a3a215380/README.md) | rate of its test | simulation |
| spi target | Chameleon | [1.76 MHz](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/rates.md) | safe at every phase of its clock | simulation |
| spi target | Cleo | [4 MHz](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | highest rate in simulation | simulation |
| spi target | Four harts | [5.9 MHz](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | fastest in simulation | simulation |
| spi target | Four harts | [5.5 MHz](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | once a search has set when a reply changes | FPGA |
| spi target | Lyrebird | [5 MHz](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/docs/protocols.md) | fastest at a divider of 2 | simulation |
| quad spi | Vernier 256 | [60 Mbit/s](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/docs/protocols.md) | four wires at 15 MHz | simulation |
| quad spi | PRISM | [60 Mbit/s](https://github.com/kdp1965/ihp-um-janestreet-prism/blob/68813dc522ed5ebc8d444b954d896bddd7d337a5/README.md) | four wires at 15 MHz with a flash chip | FPGA |
| i2c controller | Vernier 256 | [0.4 MHz](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/docs/protocols.md) | with clock stretching | FPGA |
| i2c controller | PRISM | [0.4 MHz](https://github.com/kdp1965/ihp-um-janestreet-prism/blob/68813dc522ed5ebc8d444b954d896bddd7d337a5/README.md) | 271 frames with a display and no error | FPGA |
| i2c controller | Tessera | [0.4 MHz](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md) | rate of its test | simulation |
| i2c controller | Chameleon | [1.67 MHz](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/rates.md) | fastest setting whose test passes | simulation |
| i2c controller | Cleo | [0.83 MHz](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | highest rate in simulation | simulation |
| i2c controller | Four harts | [1 MHz](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | with clock stretching | simulation |
| i2c by its standard | Loom | [0.3906 MHz](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md) | every time of its standard measured | simulation |
| i2c by its standard | Chameleon | [0.625 MHz](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/tools/chameleon/speed/table.md) | fastest which keeps every time of its standard | simulation |
| i2c by its standard | Lyrebird | [0.4 MHz](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/docs/protocols.md) | every time of its standard measured | simulation |
| i2c target | Vernier 256 | [0.4 MHz](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/docs/protocols.md) | answers as a memory | simulation |
| i2c target | Tessera | [0.4 MHz](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md) | answers as a memory of 256 bytes | simulation |
| i2c target | Loom | [0.4 MHz](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md) | answers as a memory of 256 bytes | simulation |
| i2c target | Chameleon | [0.833 MHz](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/rates.md) | safe at every phase of its clock | simulation |
| i2c target | Cleo | [0.4 MHz](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | highest rate in simulation | simulation |
| i2c target | Lyrebird | [0.4 MHz](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/docs/protocols.md) | rate of its test | simulation |
| i2c target | Four harts | [0.417 MHz](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | messages from a microcontroller | FPGA |
| can | Vernier 256 | [0.5 Mbit/s](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/fpga/README.md) | 200 frames each way with a hard CAN controller | FPGA |
| can | PRISM | [0.5 Mbit/s](https://github.com/kdp1965/ihp-um-janestreet-prism/blob/68813dc522ed5ebc8d444b954d896bddd7d337a5/README.md) | 100 frames each way with a USB adapter | FPGA |
| can | Tessera | [0.5 Mbit/s](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md) | frames with checksum and answer | simulation |
| can | Loom | [0.5 Mbit/s](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md) | sender and receiver on two threads | simulation |
| can | Moirai | [0.5 Mbit/s](https://github.com/membaye/moiraitest/blob/2c566a866dd92d2035681e923d59c70a3a215380/README.md) | arbitration and retries | simulation |
| can | Chameleon | [1 Mbit/s](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/rates.md) | fastest setting whose test passes | simulation |
| can | Cleo | [1 Mbit/s](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | highest rate in simulation | simulation |
| can | Four harts | [0.5 Mbit/s](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | 35100 frames with none wrong | FPGA |
| can | Lyrebird | [0.5 Mbit/s](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/docs/protocols.md) | sender | simulation |
| usb | Vernier 256 | [12 Mbit/s](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/docs/protocols.md) | a mouse against a model of a port | simulation |
| usb | Vernier 64 | [12 Mbit/s](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/docs/results.md) | host and device on two engines | FPGA |
| usb | Escapement | [12 Mbit/s](https://github.com/parthDOOM/escapement/blob/e16189eda4dc987ab72d5406f293320d560e6330/README.md) | typed 6 of 6 lines into a PC as a keyboard | FPGA |
| usb | Wirelingo | [12 Mbit/s](https://github.com/josusanmartin/wirelingo/blob/1979e4cb94c25347b3cf7331208c77603f3f3281/README.md) | a device at 48 MHz | simulation |
| usb | PRISM | [12 Mbit/s](https://github.com/kdp1965/ihp-um-janestreet-prism/blob/68813dc522ed5ebc8d444b954d896bddd7d337a5/README.md) | a computer found its device | FPGA |
| usb | Resolve Research | [1.5 Mbit/s](https://github.com/mrnathanhumphrey-droid/protocol-emulator-asic/blob/d7af8940d117d7e0c6d1ad11bbe7a7b267109826/README.md) | a PC found its keyboard | FPGA |
| usb | Tessera | [1.5 Mbit/s](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md) | a Linux kernel found its mouse | simulation |
| usb | Loom | [1.5 Mbit/s](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md) | a mouse at 50 MHz | simulation |
| usb | Moirai | [1.5 Mbit/s](https://github.com/membaye/moiraitest/blob/2c566a866dd92d2035681e923d59c70a3a215380/README.md) | packets | simulation |
| usb | Chameleon | [1.5 Mbit/s](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/rates.md) | packets | simulation |
| usb | Cleo | [1.5 Mbit/s](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | a device at 48 MHz | simulation |
| usb | Lyrebird | [1.5 Mbit/s](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/docs/protocols.md) | a device with reports | simulation |
| usb | Four harts | [12 Mbit/s](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | a PC read 6003 reports with none lost | FPGA |
| ethernet | Vernier 256 | [10 Mbit/s](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/docs/protocols.md) | sends and receives | simulation |
| ethernet | Escapement | [10 Mbit/s](https://github.com/parthDOOM/escapement/blob/e16189eda4dc987ab72d5406f293320d560e6330/README.md) | sent 20 of 20 frames and received 25 of 25 | FPGA |
| ethernet | PRISM | [10 Mbit/s](https://github.com/kdp1965/ihp-um-janestreet-prism/blob/68813dc522ed5ebc8d444b954d896bddd7d337a5/README.md) | frames on a switch and 41 of 41 received | FPGA |
| ethernet | Resolve Research | [10 Mbit/s](https://github.com/mrnathanhumphrey-droid/protocol-emulator-asic/blob/d7af8940d117d7e0c6d1ad11bbe7a7b267109826/README.md) | answered 47 of 48 requests of a PC | FPGA |
| ethernet | Tessera | [10 Mbit/s](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md) | sent 200 of 200 frames and received 12000 of 12000 | FPGA |
| ethernet | Loom | [10 Mbit/s](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md) | answers ARP and ping at 40 MHz | simulation |
| ethernet | Moirai | [10 Mbit/s](https://github.com/membaye/moiraitest/blob/2c566a866dd92d2035681e923d59c70a3a215380/README.md) | frames of 1518 bytes | simulation |
| ethernet | Cleo | [10 Mbit/s](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | at 40 MHz | simulation |
| ethernet | Four harts | [10 Mbit/s](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | 50 of 50 frames reached a PC with an older version | FPGA |
| ethernet | Lyrebird | [10 Mbit/s](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/docs/protocols.md) | sends and receives frames of 1518 bytes | simulation |
| jtag host | Vernier 64 | [5 MHz](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/docs/results.md) | random scans | simulation |
| jtag host | PRISM | [10 MHz](https://github.com/kdp1965/ihp-um-janestreet-prism/blob/68813dc522ed5ebc8d444b954d896bddd7d337a5/README.md) | read a Zynq chip | FPGA |
| jtag host | Loom | [0.781 MHz](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md) | reset and identity | simulation |
| jtag host | Chameleon | [3.75 MHz](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/rates.md) | fastest setting whose test passes | simulation |
| jtag host | Cleo | [6.25 MHz](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | highest rate in simulation | simulation |
| jtag host | Four harts | [3.125 MHz](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | fastest in simulation | simulation |
| jtag host | Lyrebird | [3.75 MHz](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/docs/protocols.md) | rate of its scan loop | simulation |
| jtag target | Four harts | [1.14 MHz](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | 60056 scans by a debug probe with none wrong | FPGA |
| swd host | Vernier 64 | [3 MHz](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/docs/results.md) | a read nobody answers | simulation |
| swd host | Loom | [0.781 MHz](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md) | reads an identity | simulation |
| swd host | Chameleon | [3.75 MHz](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/rates.md) | fastest setting whose test passes | simulation |
| swd host | Cleo | [8.3 MHz](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | highest rate in simulation | simulation |
| swd target | Four harts | [1.2 MHz](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | fastest in simulation | simulation |
| host link | Wirelingo | [199.9 Mbit/s](https://github.com/josusanmartin/wirelingo/blob/1979e4cb94c25347b3cf7331208c77603f3f3281/docs/info.md) | bursts of 4096 words on four wires | simulation |
| host link | Tessera | [18.5 Mbit/s](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md) | four lanes from a microcontroller | simulation |
| answer | Cleo | [70 to 90 ns](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | 3 to 4 clocks from an input edge to an output edge | simulation |
| answer | Four harts | [100 ns](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | a program which first sees an edge | FPGA |
| aimed answer | Four harts | [20 ns](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | a reply aimed ahead of a clock edge | FPGA |
| output step | Vernier 256 | [0.23 ns](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/README.md) | typical corner of its layout | layout |
| output step | Vernier 64 | [0.4 ns](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/README.md) | step of its delay lines | layout |
| output step | Four harts | [1 ns](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | step of its delay lines | layout |
| input step | Vernier 256 | [0.41 ns](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/README.md) | step of an edge time | layout |
| input step | Vernier 64 | [0.4 ns](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/README.md) | step of an edge time | layout |
| reload | Wirelingo | [100 ps](https://github.com/josusanmartin/wirelingo/blob/1979e4cb94c25347b3cf7331208c77603f3f3281/README.md) | largest move of an edge of another core during a reload | layout |
| reload | Lyrebird | [0 clocks](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/README.md) | no edge of a sound moved during five reloads | layout |
| reload | Tessera | [4 reloads](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md) | one engine while two others sent | FPGA |
| reload time | Moirai | [a few ms](https://github.com/membaye/moiraitest/blob/2c566a866dd92d2035681e923d59c70a3a215380/README.md) | one load over its host port | simulation |
| programs at once | Moirai | [16](https://github.com/membaye/moiraitest/blob/2c566a866dd92d2035681e923d59c70a3a215380/README.md) | threads on one shared pipeline |  |
| programs at once | Resolve Research | [5](https://github.com/mrnathanhumphrey-droid/protocol-emulator-asic/blob/d7af8940d117d7e0c6d1ad11bbe7a7b267109826/README.md) | lanes on one engine |  |
| programs at once | Vernier 256 | [4](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/README.md) | threads |  |
| programs at once | Escapement | [4](https://github.com/parthDOOM/escapement/blob/e16189eda4dc987ab72d5406f293320d560e6330/README.md) | threads |  |
| programs at once | Loom | [4](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md) | threads on one shared pipeline |  |
| programs at once | Chameleon | [4](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/README.md) | engines beside two lanes for line codes |  |
| programs at once | Cleo | [4](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | engines |  |
| programs at once | Four harts | [4](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | harts on two cores |  |
| programs at once | Tessera | [3](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md) | engines |  |
| programs at once | Wirelingo | [3](https://github.com/josusanmartin/wirelingo/blob/1979e4cb94c25347b3cf7331208c77603f3f3281/README.md) | cores |  |
| programs at once | Vernier 64 | [2](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/README.md) | engines |  |
| programs at once | Lyrebird | [2](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/README.md) | engines |  |
| programs | Vernier 256 | [115](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/README.md) | programs |  |
| programs | Vernier 64 | [89](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/README.md) | programs |  |
| programs | Escapement | [107](https://github.com/parthDOOM/escapement/blob/e16189eda4dc987ab72d5406f293320d560e6330/docs/31-PROTOCOLS.md) | programs for 62 protocols |  |
| programs | Wirelingo | [96](https://github.com/josusanmartin/wirelingo/blob/1979e4cb94c25347b3cf7331208c77603f3f3281/README.md) | programs |  |
| programs | PRISM | [50](https://github.com/kdp1965/ihp-um-janestreet-prism/blob/68813dc522ed5ebc8d444b954d896bddd7d337a5/README.md) | 43 of these for 30 protocols and functions |  |
| programs | protocol-emulator | [72](https://github.com/MarcosAsh/protocol-emulator/blob/c78e5417ae3473abd44fbd64c5d9238e17cc6516/README.md) | programs with a proof of their timing |  |
| programs | Loom | [330](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md) | programs |  |
| programs | Cleo | [112](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | programs for 130 pairs of protocol and role |  |
| programs | Four harts | [183](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/docs/claims.md) | program files |  |
| programs | Lyrebird | [120](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/README.md) | programs for 69 protocols |  |
| middle program | Vernier 256 | [55 instructions](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/README.md) | median of all programs |  |
| middle program | Vernier 64 | [45 instructions](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/docs/results.md) | half of its programs for unfamiliar protocols hold no more |  |
| largest program | Vernier 256 | [293 instructions](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/README.md) | a USB full speed mouse |  |
| largest program | Vernier 64 | [177 instructions](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/docs/results.md) | for an unfamiliar protocol |  |
| largest program | Cleo | [227 words](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/docs/limits.md) | range is 4 to 227 |  |
| largest program | Four harts | [833 instructions](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | room is 1024 in each core |  |
| program memory | Vernier 256 | [512 instructions](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/README.md) | shared by four threads |  |
| program memory | Vernier 64 | [512 instructions](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/README.md) | two engines of 256 |  |
| program memory | Escapement | [1024 instructions](https://github.com/parthDOOM/escapement/blob/e16189eda4dc987ab72d5406f293320d560e6330/docs/00-WRITEUP.md) | one memory of 32 bit words |  |
| program memory | Wirelingo | [768 instructions](https://github.com/josusanmartin/wirelingo/blob/1979e4cb94c25347b3cf7331208c77603f3f3281/README.md) | three cores of 256 |  |
| program memory | Tessera | [768 words](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md) | three engines of 256 for program and data |  |
| program memory | Loom | [512 words](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md) | 16 bits each for program and data |  |
| program memory | Moirai | [512 instructions](https://github.com/membaye/moiraitest/blob/2c566a866dd92d2035681e923d59c70a3a215380/README.md) | shared by 16 threads |  |
| program memory | Chameleon | [1024 words](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/README.md) | shared by four engines |  |
| program memory | Cleo | [512 words](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | shared by four engines |  |
| program memory | Four harts | [2048 instructions](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | two cores of 1024 |  |
| program memory | Lyrebird | [512 instructions](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/README.md) | two engines of 256 |  |
| first run | Vernier 64 | [38 of 45](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/docs/results.md) | first run on its board and 6 of 7 misses were faults of a test | FPGA |
| first run | Lyrebird | [15 of 16](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/README.md) | known protocols with hidden tests | simulation |
| first run | Lyrebird | [23 of 32](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/README.md) | invented protocols and all 9 misses were one fault of its bench | simulation |
| first run | protocol-emulator | [11 of 14](https://github.com/MarcosAsh/protocol-emulator/blob/c78e5417ae3473abd44fbd64c5d9238e17cc6516/README.md) | on one build of its board | FPGA |
| first run | protocol-emulator | [24 of 24](https://github.com/MarcosAsh/protocol-emulator/blob/c78e5417ae3473abd44fbd64c5d9238e17cc6516/README.md) | invented exchanges | FPGA |
| first run | Four harts | [11 of 12](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/docs/flexibility.md) | invented protocols | simulation |
| last run | Vernier 64 | [45 of 45](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/docs/results.md) | every pin protocol of sigrok it had no program for | FPGA |
| last run | Chameleon | [37 of 37](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/prereg.md) | a sealed list | simulation |
| last run | Chameleon | [927 of 1000](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/README.md) | random codes on one wire and a compiler refused 73 | simulation |
| last run | Tessera | [8 of 8](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md) | drawn from 29 by a public number | simulation |
| last run | Vernier 256 | [28 of 28](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/docs/writeup.md) | every protocol of one more list | simulation |
| last run | Escapement | [24 of 24](https://github.com/parthDOOM/escapement/blob/e16189eda4dc987ab72d5406f293320d560e6330/README.md) | 8 drawn and 16 more though later checks found faults in some | simulation |
| last run | Four harts | [31 of 31](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | 14 known and 17 invented | simulation |
| last run | Lyrebird | [48 of 48](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/README.md) | 16 known and 32 invented | simulation |
| last run | protocol-emulator | [37 of 38](https://github.com/MarcosAsh/protocol-emulator/blob/c78e5417ae3473abd44fbd64c5d9238e17cc6516/README.md) | 14 known with LIN in part and 24 invented | FPGA |
| naming | Resolve Research | [37 of 40](https://github.com/mrnathanhumphrey-droid/protocol-emulator-asic/blob/d7af8940d117d7e0c6d1ad11bbe7a7b267109826/README.md) | a PC names a signal from what its chip recorded | FPGA |
| naming | Resolve Research | [40 of 40](https://github.com/mrnathanhumphrey-droid/protocol-emulator-asic/blob/d7af8940d117d7e0c6d1ad11bbe7a7b267109826/README.md) | second round after its listener was improved | FPGA |
| naming | Tessera | [400 of 400](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md) | random line codes named by a PC | simulation |
| recordings | Chameleon | [373 of 407](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/docs/recordings.md) | knows which protocol and hears all that sigrok hears | simulation |
| recordings | Lyrebird | [31 recordings](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/docs/verification/real-captures.md) | knows which protocol | simulation |
| recordings | Escapement | [21 devices](https://github.com/parthDOOM/escapement/blob/e16189eda4dc987ab72d5406f293320d560e6330/README.md) | recordings of real devices played into its programs | simulation |
| faults | Vernier 256 | [1848 of 2190](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/README.md) | 42 did not compile and 300 have reasons | simulation |
| faults | Vernier 64 | [1363 of 1379](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/README.md) | 13 change nothing and 3 are no valid Verilog | proof |
| faults | Escapement | [948 of 1045](https://github.com/parthDOOM/escapement/blob/e16189eda4dc987ab72d5406f293320d560e6330/README.md) | 35 change nothing and 62 were left out | simulation |
| faults | Moirai | [33 of 40](https://github.com/membaye/moiraitest/blob/2c566a866dd92d2035681e923d59c70a3a215380/README.md) | random changes against its model | simulation |
| faults | Loom | [1191 of 1363](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md) | receiver only and 172 change nothing | simulation |
| faults | Chameleon | [682 of 687](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/README.md) | 527 of 527 around its engines and 155 of 160 inside | proof |
| faults | Cleo | [327 of 332](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | 5 change nothing | proof |
| faults | Lyrebird | [3229 of 3474](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/README.md) | 245 change nothing | simulation |
| faults | Resolve Research | [234 of 241](https://github.com/mrnathanhumphrey-droid/protocol-emulator-asic/blob/d7af8940d117d7e0c6d1ad11bbe7a7b267109826/docs/claims.json) | planted by hand and 7 have reasons | simulation |
| clock | Vernier 256 | [60 MHz](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/README.md) | slow corner | layout |
| clock | Vernier 64 | [60 MHz](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/README.md) | all corners | layout |
| clock | Escapement | [50 MHz](https://github.com/parthDOOM/escapement/blob/e16189eda4dc987ab72d5406f293320d560e6330/README.md) | all corners | layout |
| clock | Wirelingo | [52.3 MHz](https://github.com/josusanmartin/wirelingo/blob/1979e4cb94c25347b3cf7331208c77603f3f3281/README.md) | slow corner | layout |
| clock | PRISM | [45 MHz](https://github.com/kdp1965/ihp-um-janestreet-prism/blob/68813dc522ed5ebc8d444b954d896bddd7d337a5/README.md) | slow corner and 72 typical | layout |
| clock | protocol-emulator | [48 MHz](https://github.com/MarcosAsh/protocol-emulator/blob/c78e5417ae3473abd44fbd64c5d9238e17cc6516/README.md) | slow corner | layout |
| clock | Resolve Research | [60 MHz](https://github.com/mrnathanhumphrey-droid/protocol-emulator-asic/blob/d7af8940d117d7e0c6d1ad11bbe7a7b267109826/README.md) | slow corner | layout |
| clock | Tessera | [62.5 MHz](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md) | slow corner | layout |
| clock | Loom | [45 MHz](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md) | slow corner | layout |
| clock | Moirai | [44.8 MHz](https://github.com/membaye/moiraitest/blob/2c566a866dd92d2035681e923d59c70a3a215380/README.md) | slow corner and 72.5 typical | layout |
| clock | Chameleon | [60 MHz](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/README.md) | slow corner | layout |
| clock | Cleo | [50 MHz](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | slow corner | layout |
| clock | Four harts | [50 MHz](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/b04744d43727f3ba2db847a309eab756a0868b0b/README.md) | all corners | layout |
| clock | Lyrebird | [60 MHz](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/README.md) | slow corner | layout |
| cells | Vernier 256 | [47558](https://github.com/danieltyukov/jane-street-protocol-emulator/blob/00b0097475c664168e036116580cf602e4103b68/README.md) | standard cells | layout |
| cells | Vernier 64 | [32312](https://github.com/conboy/vernier/blob/d7c40385cd167aea939496867296b108e9ceaa6a/README.md) | standard cells | layout |
| cells | Escapement | [42080](https://github.com/parthDOOM/escapement/blob/e16189eda4dc987ab72d5406f293320d560e6330/README.md) | standard cells | layout |
| cells | Wirelingo | [42981](https://github.com/josusanmartin/wirelingo/blob/1979e4cb94c25347b3cf7331208c77603f3f3281/README.md) | standard cells | layout |
| cells | protocol-emulator | [48649](https://github.com/MarcosAsh/protocol-emulator/blob/c78e5417ae3473abd44fbd64c5d9238e17cc6516/README.md) | standard cells | layout |
| cells | Loom | [50136](https://github.com/thomasgilbert481/tt_um_loom/blob/d421102fc5ef5eede02d78c90840cb46db171fd5/README.md) | standard cells | layout |
| cells | Moirai | [36411](https://github.com/membaye/moiraitest/blob/2c566a866dd92d2035681e923d59c70a3a215380/README.md) | standard cells | layout |
| cells | Chameleon | [39530](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/f00e0ed6ad79d825684623f5511ad40d21287e8b/README.md) | standard cells | layout |
| cells | Cleo | [33473](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/README.md) | standard cells | layout |
| power | Escapement | [4.36 mW](https://github.com/parthDOOM/escapement/blob/e16189eda4dc987ab72d5406f293320d560e6330/docs/00-WRITEUP.md) | sends a UART at 50 MHz | layout |
| power | Cleo | [8.76 to 11.32 mW](https://github.com/NotCleo/JS-PE/blob/68f2f6f4dc355b90a74e464c67f10f935d86c801/docs/limits.md) | simulated activity at 50 MHz | layout |
| power | Lyrebird | [16 mW](https://github.com/xiuruichen/Jane-Street-ASIC/blob/35287f643e61b79da04d1d344a04d5824e673b2c/docs/writeup/lyrebird.md) | at 60 MHz | layout |
<!-- end field -->

## Run

```
pip install -r test/requirements.txt
python3 bench/run.py
python3 bench/table.py bench/rates.csv --into docs/benchmarks.md
```

`bench/table.csv` then holds all of these as one list.
