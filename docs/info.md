## How it works

Up to 14 threads share one processor. Each thread also has a port of its own, which shifts bits in and out on exact clocks while programs compute.

A thread can split into up to 14 copies, and each copy holds a different guess, such as a baud rate, a clock edge or which wire is which. Each received bit can carry a claim, and a false claim removes a copy on that same clock. Pin changes, queue words and shared memory writes of a copy take effect only once no rival is left, so a guess which loses leaves no trace outside its own slot.

A recorder keeps last 511 changes of four wires. A guess made late replays these up to 128 clocks per clock, then goes on live, so a first message is kept if its name comes within 511 changes.

Programs load through an SPI port. docs/isa.md lists every instruction, and programs/ holds examples.

https://asic2027.netlify.app runs this chip in a browser, so a program can be tried without a board.

## How to test

Set clk to 60 MHz and pulse rst_n low. Connect an SPI controller in mode 0, at most 12 MHz, to HOST_CS_N, HOST_MOSI, HOST_SCK and HOST_MISO.

1. Run `python3 tools/asm.py programs/uart_tx.s` for program words
2. Send 0x10, address 0x0000, then each word with its low half first
3. Send 0x60 and start address 0x0000
4. Send 0x40 and 0x0041 to queue a letter A
5. Read UART output at 115200 baud, 8 data bits, no parity

On Tiny Tapeout's demo board docs/demoboard.md has 11 checks of this chip, which need no wire.

For an unknown device, connect its wires to IO0 to IO3 in any order, then

1. Run `python3 tools/asm.py programs/nine.s`, send each program word as above, and send each line with @ after 0x20 and its address
2. Send 0xA0, address 0x0002, then 0x4CD1 and 0x0000, a checksum rule for CAN
3. Send 0x60 and start address 0x0000
4. Read queue 1 with 0x51, which gives a name, then a word with wires, then traffic

docs/protocols.md lists nine names and what comes after each. programs/number.s also names a digit drawn as 16 rows of 16 dots, and queue 1 then ends with 0x8000 plus this digit.

## External hardware

Any SPI controller, such as an RP2040 board, loads programs and moves data. Devices need 3.3 V levels, and some buses need a part of their own.

- a pull up on each open drain wire, such as I2C, PS/2 and 1-Wire
- 1.5 kohm from uo0 to one data wire for a USB keyboard, and 15 kohm to ground on both data wires for a USB host
- a transceiver for CAN, LIN and RS-485
- a transformer and a line receiver for 10BASE-T
- a demodulator for infrared

Each program in programs/ names wires of its parts in its first lines.
