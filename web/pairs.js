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
  { name: "SPI registers", a: "spi_ctrl", b: "spi_regs", tells: "Chip A stores an alarm time of half past seven and reads this time back",
    wires: "cs uio0 uio0, mosi uio1 uio1, miso uio2 uio2, sck uio3 uio3", say: ["2 7 0x11E wait 10 0x82 0 0x100", ""], ms: 0.5, heard: ["q1 0xFF 0xFF 0xFF 0xFF 7 30", "m2 7 30"] },
  { name: "I2C registers", a: "i2c_ctrl", b: "i2c_regs", tells: "Chip A sets a clock to half past twelve and reads this time back",
    wires: "scl uio2 uio2, sda uio3 uio3", say: ["0x1A0 2 30 0x20C 0x1A0 2 0x1A1 0x400 0xE00", ""], ms: 0.5, heard: ["q1 0 0 0 0 0 0 0 30 12", "m2 30 12"] },
  { name: "CAN bus", a: "can", b: "can", tells: "A mechanic asks how fast a car's engine turns and hears 1726 turns a minute",
    wires: "bus uo0 ui0, ui0 uo0, uo0 uo0", say: ["c1 0x4CD1 q0 8 0x7DF 2 1 12 0 0 0 0 0", "c1 0x4CD1 q0 wait 300 8 0x7E8 4 65 12 26 248 0 0 0"], quick: [{ BIT: 120 }, { BIT: 120 }], ms: 0.7, heard: ["q1 8 0x7E8 4 65 12 26 248 0 0 0", "q1 8 0x7DF 2 1 12 0 0 0 0 0"] },
  { name: "USB keyboard", a: "usb_host", b: "usb_kbd", tells: "A computer finds a keyboard, learns what this keyboard can do, then hears key A",
    wires: "d+ uio0 uio0 low, d- uio1 uio1 uo0", say: ["c0 0x14", "c0 0x14 q0 0 0 4 0 0 0 0 0"], quick: [{ ATTACH: 600, FRAME: 7700, 45000: 5000, RESET: 1, REST: 1, EVERY: 1, BIT: 20 }, { BIT: 20 }], ms: 2.5, heard: ["q1 18 1 16 1 0 0 0 8 0x100 0x100 18 1 16 1 0 0 0 8 9 18 1 0 0 1 0 0 0 1 0x100 9 2 34 0 1 1 0 160 50 9 4 0 0 1 3 1 1 0 9 33 17 1 0 1 34 63 0 7 5 129 3 8 0 10 0x100 0x100 0x100 0x100 0 0 4 0 0 0 0 0 0x200", ""] },
];
