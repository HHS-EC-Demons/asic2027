// programs which speak with each other on two of our chips, in order of docs/protocols.md
//   name    what a visitor picks, its protocol first
//   a, b    a program for each chip
//   tells   what happens in this talk
//   wires   which pins are joined, nets() in duo.js tells how to write these
//   say     what both hosts do, orders() there tells how to write this
//   quick   constants which make slow wires quick enough to watch
//   ms      how long this talk takes
//   heard   what both hosts hear at least, q1 for words out of queue 1 and m16 for memory from word 16 on
export const PAIRS = [
  { name: "UART", a: "uart_tx", b: "uart_rx", tells: "Chip A sends a word letter by letter over one wire, and chip B reads along",
    wires: "tx uo0 ui0", say: ['"hello"', ""], ms: 1, heard: ["", 'q1 "hello"'] },
  { name: "UART, unknown speed", a: "uart_tx", b: "uart_guess", tells: "Nobody tells chip B a speed, so chip B finds one and loses no letter",
    wires: "tx uo0 ui0", say: ['"hello, who is there"', ""], quick: [{ BIT: 130 }], ms: 1, heard: ["", 'q1 65 "hello, who is there"'] },
  { name: "UART, unknown polarity", a: "uart_tx", b: "uart_late", tells: "One wire is upside down at a secret speed, but chip B reads each letter",
    wires: "tx uo0 ui0 not", say: ['"hello late chip"', ""], quick: [{ BIT: 65 }], ms: 1.3, heard: ["", 'q1 1 32 "hello late chip"'] },
  { name: "UART, quick guess", a: "uart_tx", b: "uart_soon", tells: "Eight copies of a listener each try one speed, and wrong ones stop at once",
    wires: "tx uo0 ui0", say: ['"which speed"', ""], quick: [{ BIT: 260 }], ms: 1, heard: ["", 'q1 130 "which speed"'] },
  { name: "UART, 9 bits", a: "uart_any_tx", b: "uart_any_rx", tells: "Chip A sends numbers of nine bits with a check bit, then a long low signal",
    wires: "tx uo0 ui0", say: ["0x141 0x42 0x1FF 0 0x8000 0x9FFF 0x155", ""], quick: [{ BIT: 60, BITS: 9, PAR: 7 }, { BIT: 60, BITS: 9, PAR: 7 }], ms: 1, heard: ["", "q1 0x141 0x42 0x1FF 0 0xA000 0x155"] },
  { name: "RS-485", a: "rs485", b: "rs485", tells: "Two chips share one pair of wires, one says hello and another says ok",
    wires: "bus uo0 ui0 +uo1, ui0 uo0, uo0 uo0", say: ['"hell" 0x16F', 'wait 600 "o" 0x16B'], ms: 1, heard: ['q1 "hellook"', 'q1 "hellook"'] },
  { name: "Modbus", a: "uart_any_tx", b: "modbus", tells: "Chip A sets a heater to 23.5 degrees, and chip B stores and repeats this order",
    wires: "bus uo0 ui0, uo0 uo0 +uo1", say: ["wait 200 17 6 0 1 0 235 0x9A 0xD5", "m0 0 0"], quick: [{ BIT: 130, PAR: 6 }, { BIT: 130, T15: 1500 }], ms: 1, heard: ["", "m0 0 235"] },
  { name: "LIN bus", a: "lin_cmd", b: "lin_resp", tells: "A car reads 23.5 degrees from a sensor, then opens a window halfway",
    wires: "bus uo0 ui0, ui0 uo0, uo0 uo0", say: ["0x210 0x2121 50", "m16 0x8402 m33 0x501 m64 235 0 m80 0"], quick: [{ BIT: 610 }, { TICK: 25 }], ms: 1.4, heard: ["q1 235 0 0x100 0x100", "q1 0x110 0x21 m80 50"] },
  { name: "DMX512 stage light", a: "dmx_tx", b: "dmx_rx", tells: "A light desk sets a stage lamp to full brightness in orange",
    wires: "data uo0 ui0", say: ["0x100 255 255 128 0 0x100", "m0 0 0 0 0"], ms: 1, heard: ["", "m0 255 255 128 0 m126 4 1"] },
  { name: "MIDI", a: "midi_tx", b: "midi_rx", tells: "A keyboard plays a chord of three notes on a synthesizer",
    wires: "midi uo0 ui0", say: ["0x903C 100 0x9040 100 0x9043 100", ""], quick: [{ BIT: 480 }, { BIT: 480 }], ms: 1, heard: ["", "q1 0x903C 100 0x9040 100 0x9043 100"] },
  { name: "SBUS radio control", a: "sbus_tx", b: "sbus_rx", tells: "A radio receiver in a model plane passes on 16 sticks and switches",
    wires: "sbus uo0 ui0 low", say: ["m0 992 992 1811 172 1811 172 992 992 0 1 2 3 1024 2047 1365 682 m16 3", ""], quick: [{ BIT: 60, TICK: 1800 }, { BIT: 60 }], ms: 1, heard: ["", "m0 992 992 1811 172 1811 172 992 992 0 1 2 3 1024 2047 1365 682 m16 3 m17 1"] },
  { name: "IrDA light", a: "irda", b: "irda", tells: "Two pocket computers face each other and swap words as flashes of infrared light",
    wires: "light uo0 ui0 light1, answer ui0 uo0 light1", say: ['"hello"', 'wait 550 "hi"'], ms: 1, heard: ['q1 "hi"', 'q1 "hello"'] },
  { name: "ISO 7816 chip card", a: "iso7816", b: "iso7816", tells: "A phone resets a SIM card, hears an answer and opens a main folder",
    wires: "io uio0 uio0, clk uo0 ui0, rst uo1 ui1", say: ["0x102 0xA0 0xA4 0 0 2 0x101 0x3F 0 0x102", "wait 200 0x3B 0 0x105 0xA4 0x102 0x9F 0x16"], quick: [{ ETU: 31 }, { ETU: 31, CARD: 1 }], ms: 2, heard: ["q1 0x3B 0 0x100 0x100 0x100 0x100 0x100 0xA4 0x100 0x100 0x9F 0x16", "q1 0x100 0x100 0xA0 0xA4 0 0 2 0x100 0x3F 0 0x100 0x100"] },
  { name: "DALI lamp", a: "dali_ctrl", b: "dali_gear", tells: "Chip A sets a lamp to half brightness and asks how bright this lamp is",
    wires: "bus uo0 ui0, ui0 uo0, uo0 uo0", say: ["0x0AE5 0x0BA0", ""], quick: [{ TE: 250 }, { TE: 250 }], ms: 1, heard: ["q1 0x100 0xE5", "m0 0xE5"] },
  { name: "SPI registers", a: "spi_ctrl", b: "spi_regs", tells: "Chip A stores an alarm time of half past seven and reads this time back",
    wires: "cs uio0 uio0, mosi uio1 uio1, miso uio2 uio2, sck uio3 uio3", say: ["2 7 0x11E wait 10 0x82 0 0x100", ""], ms: 0.5, heard: ["q1 0xFF 0xFF 0xFF 0xFF 7 30", "m2 7 30"] },
  { name: "SPI flash", a: "spi_ctrl", b: "flash_guess", tells: "Chip A asks who made a memory, then reads five letters out of this memory",
    wires: "cs uio0 uio0, mosi uio1 uio1, miso uio2 uio2, sck uio3 uio3", say: ["0x9F 0 0 0x100 wait 5 3 0 0 0 0 0 0 0 0x100", 'm256 "hello"'], quick: [{ HALF: 6 }], ms: 0.5, heard: ['q1 0xFF 1 2 0x15 0xFF 0xFF 0xFF 0xFF "hello"', ""] },
  { name: "SPI motion sensor", a: "spi_ctrl", b: "spi_device", tells: "A motion sensor on a flat table feels gravity and tells chip A how much",
    wires: "cs uio0 uio0, mosi uio1 uio1, miso uio2 uio2, sck uio3 uio3", say: ["0xF2 0 0 0 0 0 0x100", "q2 0 16 0 0xF0 0xFF 0 0x101"], quick: [{ PHASE: 1, INV: 2 }, { PHASE: 1, INV: 2 }], ms: 0.5, heard: ["q1 0 16 0 0xF0 0xFF 0 1", "q3 0xF2 0 0 0 0 0 0"] },
  { name: "SPI display", a: "spi_dc", b: "display", tells: "Chip A paints one red dot and one green dot on a small screen",
    wires: "cs uio0 uio0, sda uio1 uio1, d/c uio2 uio2, sck uio3 uio3", say: ["0x2C 0x1F8 0x100 0x107 0x3E0", ""], quick: [{ HALF: 8 }], ms: 0.3, heard: ["q1 0", "q1 0x2C 0x1F8 0x100 0x107 0x1E0"] },
  { name: "SPI on one wire", a: "spi3_ctrl", b: "spi3_device", tells: "A mouse tells a computer how far a hand moved, 5 left and 7 up",
    wires: "cs uio0 uio0, sdio uio1 uio1, sck uio3 uio3", say: ["3 0x300 4 0x300", "q2 0x100 0xFB 0x100 7"], quick: [{ HALF: 60 }], ms: 0.5, heard: ["q1 0xFB 7", "q3 3 4"] },
  { name: "SPI daisy chain", a: "spi_ctrl", b: "spi_link", tells: "Chip A pushes 32 bits into a chain, and chip B keeps 16 of these",
    wires: "cs uio0 uio0, mosi uio1 uio1, miso uio2 uio2, sck uio3 uio3", say: ["0x12 0x34 0x56 0x178", ""], ms: 0.3, heard: ["q1 0 0 0x12 0x34", "q1 0x5678"] },
  { name: "I2C registers", a: "i2c_ctrl", b: "i2c_regs", tells: "Chip A sets a clock to half past twelve and reads this time back",
    wires: "scl uio2 uio2, sda uio3 uio3", say: ["0x1A0 2 30 0x20C 0x1A0 2 0x1A1 0x400 0xE00", ""], ms: 0.5, heard: ["q1 0 0 0 0 0 0 0 30 12", "m2 30 12"] },
  { name: "CAN bus", a: "can", b: "can", tells: "A mechanic asks how fast a car's engine turns and hears 1726 turns a minute",
    wires: "bus uo0 ui0, ui0 uo0, uo0 uo0", say: ["c1 0x4CD1 q0 8 0x7DF 2 1 12 0 0 0 0 0", "c1 0x4CD1 q0 wait 300 8 0x7E8 4 65 12 26 248 0 0 0"], quick: [{ BIT: 120 }, { BIT: 120 }], ms: 0.7, heard: ["q1 8 0x7E8 4 65 12 26 248 0 0 0", "q1 8 0x7DF 2 1 12 0 0 0 0 0"] },
  { name: "USB keyboard", a: "usb_host", b: "usb_kbd", tells: "A computer finds a keyboard, learns what this keyboard can do, then hears key A",
    wires: "d+ uio0 uio0 low, d- uio1 uio1 uo0", say: ["c0 0x14", "c0 0x14 q0 0 0 4 0 0 0 0 0"], quick: [{ ATTACH: 600, FRAME: 7700, 45000: 5000, RESET: 1, REST: 1, EVERY: 1, BIT: 20 }, { BIT: 20 }], ms: 2.5, heard: ["q1 18 1 16 1 0 0 0 8 0x100 0x100 18 1 16 1 0 0 0 8 9 18 1 0 0 1 0 0 0 1 0x100 9 2 34 0 1 1 0 160 50 9 4 0 0 1 3 1 1 0 9 33 17 1 0 1 34 63 0 7 5 129 3 8 0 10 0x100 0x100 0x100 0x100 0 0 4 0 0 0 0 0 0x200", ""] },
];
